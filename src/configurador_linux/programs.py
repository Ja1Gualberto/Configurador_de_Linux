"""Planejamento local e execução explícita de pacotes, sem elevação na GUI."""

from dataclasses import dataclass
from hashlib import sha256
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
from tempfile import TemporaryDirectory, TemporaryFile
from urllib.parse import urlsplit

from . import adapters, conflicts, package_bridge as bridge
from .core import Capabilities
from .presets import validate
from .security import Invalid, read_regular

CAPABILITIES = Capabilities(plan=True, apply=True, verify=True)
AUR_URL = "https://aur.archlinux.org"
MAX_RECIPE = 512 * 1024
MAX_RECIPE_FILES = 48
SUCCESS = {"concluído", "já conforme"}


@dataclass(frozen=True)
class Program:
    name: str
    status: str
    detail: str
    target: str = ""
    version: str = ""


@dataclass(frozen=True)
class Plan:
    items: tuple[Program, ...]
    targets: tuple[str, ...]
    transaction: tuple[tuple[str, str, str], ...]
    upgrades: frozenset[str]
    warnings: tuple[str, ...]


@dataclass(frozen=True)
class Recipe:
    name: str
    commit: str
    version: str
    files: tuple[tuple[str, int, str], ...]


@dataclass(frozen=True)
class Artifact:
    recipe: Recipe
    data: bytes
    digest: str
    paths: tuple[str, ...]
    dependencies: tuple[str, ...]


def command(args, *, cwd=None, env=None, timeout=30):
    try:
        result = subprocess.run(args, cwd=cwd, env=env, timeout=timeout, check=True,
                                stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
        return result.stdout
    except (OSError, subprocess.SubprocessError):
        raise Invalid("Ferramenta indisponível ou operação recusada. Nenhum desvio de segurança foi executado.") from None


def installed(run=adapters.query):
    return dict(line.split() for line in run("pacman", "-Q").splitlines())


def repo_list(run=adapters.query):
    return {(repo, name): version for repo, name, version, *_ in
            (line.split() for line in run("pacman", "-Sl").splitlines())}


def root_helper(mode):
    return (bridge.LIBEXEC / ("install-" + mode)).is_file() and Path("/usr/bin/pkexec").is_file()


BATCH = 200  # limite de cada autorização no auxiliar administrativo


def _resolve(targets, run, checker):
    """Transação prevista para o lote, ou None se o pacman não puder instalá-lo sem decisões."""
    checker.last = None
    try:
        transaction = bridge.rows(run("pacman", "-Su", "--needed", "--print", "--print-format", "%r %n %v",
                                      *targets, timeout=100))
        bridge.official_request(targets, transaction)
    except (bridge.Refused, Invalid):
        return None
    checker.last = checker.find(transaction)
    return None if checker.last else transaction


def _resolvable(base, targets, resolve, budget, explain):
    """Somar a `base`, por bisseção, os alvos que se instalam juntos; devolve (bons, ruins)."""
    if budget[0] <= 0:
        return base, list(targets)
    budget[0] -= 1
    if resolve(tuple(base + targets)) is not None:
        return base + targets, []
    if len(targets) == 1:
        explain(targets[0])
        return base, list(targets)
    half = len(targets) // 2
    base, left_bad = _resolvable(base, targets[:half], resolve, budget, explain)
    base, right_bad = _resolvable(base, targets[half:], resolve, budget, explain)
    return base, left_bad + right_bad


def next_batch(pending, run):
    """Escolher o próximo lote instalável; pacotes problemáticos não travam os demais."""
    remaining, problems, reasons = list(pending), {}, {}
    checker = conflicts.Checker(run)

    def resolve(targets):
        return _resolve(targets, run, checker)

    def explain(target):
        if checker.last:
            first, second = checker.last
            reasons[target] = f"Conflito entre {first} e {second}; nada será removido automaticamente."

    budget = [80]  # consultas ao pacman reservadas para isolar problemas
    while remaining:
        batch = tuple(remaining[:BATCH])
        transaction = resolve(batch)
        while transaction is None and checker.last:
            # O conflito já nomeia os pacotes: retirar o alvo culpado evita a bisseção.
            culprits = [target for target in batch if target.partition("/")[2] in checker.last]
            if not culprits:
                break
            explain(culprits[-1])
            problems[culprits[-1]] = reasons[culprits[-1]]
            batch = tuple(target for target in batch if target != culprits[-1])
            transaction = resolve(batch) if batch else None
        if transaction is None and batch:
            good, bad = _resolvable([], list(batch), resolve, budget, explain)
            batch = tuple(sorted(good))
            transaction = resolve(batch) if batch else None
            if transaction is None:
                bad = [target for target in remaining[:BATCH] if target not in problems]
            problems.update((target, reasons.get(target, "Pacman não resolveu este pacote com as bases locais."))
                            for target in bad)
        if transaction is not None:
            return batch, transaction, problems
        remaining = [target for target in remaining if target not in problems]
    return (), (), problems


def make_plan(destination, doc, selected, run=adapters.query, helper=root_helper, which=shutil.which):
    validate(doc)
    env = destination.identity()
    programs = {item["name"]: item for item in doc["programs"]}
    if not selected <= programs.keys():
        raise Invalid("Seleção de programas inválida.")
    current, catalog = installed(run), repo_list(run)
    preferred = {}
    for repo, name in catalog:
        preferred.setdefault(name, repo)
    warnings = []
    if doc["environment"]["distribution"] != env["distribution"]:
        warnings.append("Distribuição diferente: o repositório explícito precisa existir no destino.")
    items = []
    for name in sorted(selected):
        item = programs[name]
        version = current.get(name)
        origin = item["origin"]
        if version:
            items.append(Program(name, "já conforme", f"Instalado: {version}. Não será substituído.", version=version))
            continue
        if origin == "repository":
            repo = item["repository"]
            target_version = catalog.get((repo, name))
            if not target_version:
                status = Program(name, "bloqueado", f"Não encontrado em {repo} no destino.")
            elif preferred[name] != repo:
                status = Program(name, "bloqueado", f"O destino prioriza {preferred[name]}; não será trocado para {repo}.")
            elif not helper("official"):
                status = Program(name, "bloqueado", "Instale o pacote nativo da aplicação para habilitar PolicyKit.")
            else:
                status = Program(name, "oficial", f"Versão disponível no destino: {target_version}.",
                                 f"{repo}/{name}", target_version)
        elif origin == "aur-user-confirmed":
            missing = [tool for tool in ("yay", "git", "makepkg", "zstd") if not which(tool)]
            if name in preferred:
                status = Program(name, "bloqueado", "Há pacote homônimo nos repositórios. Capture a origem correta.")
            elif missing:
                status = Program(name, "bloqueado", "Ferramentas ausentes: " + ", ".join(missing) + ".")
            elif not helper("aur"):
                status = Program(name, "bloqueado", "Instale o pacote nativo da aplicação para habilitar PolicyKit.")
            else:
                status = Program(name, "aur", f"Receita para revisão em {AUR_URL}/packages/{name}.")
        else:
            status = Program(name, "bloqueado", "Origem não comprovada; não será convertido em pacote AUR.")
        items.append(status)
    targets, transaction, problems = next_batch(
        sorted(item.target for item in items if item.status == "oficial"), run)
    waiting = []
    for index, item in enumerate(items):
        if item.status != "oficial" or item.target in targets:
            continue
        if item.target in problems:
            items[index] = Program(item.name, "bloqueado", problems[item.target])
        else:
            waiting.append(item.name)
            items[index] = Program(item.name, "próximo lote", "Será oferecido depois que este lote for instalado.")
    if waiting:
        warnings.append(f"Instalação em lotes de até {BATCH}: este tem {len(targets)} programa(s) e restam "
                        f"{len(waiting)}. Cada lote pede uma autorização.")
    upgrades = frozenset(name for _, name, version in transaction if name in current and current[name] != version)
    return Plan(tuple(items), targets, transaction, upgrades, tuple(warnings))


def authorize(mode, header, payload=b""):
    data = (json.dumps({"version": 1, **header}, ensure_ascii=True) + "\n").encode()
    if len(data) > bridge.MAX_HEADER or len(payload) > bridge.MAX_PACKAGE:
        raise Invalid("Solicitação acima do limite da integração administrativa.")
    # Sem timeout após pedir autorização: não encerrar uma transação que começou.
    try:
        result = subprocess.run(["/usr/bin/pkexec", "--disable-internal-agent",
                                 str(bridge.LIBEXEC / ("install-" + mode))],
                                input=data + payload, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    except OSError:
        raise Invalid("Não foi possível abrir a autorização do PolicyKit.") from None
    if result.returncode in (126, 127):
        raise Invalid("Autorização recusada, cancelada ou agente gráfico indisponível.")
    try:
        reply = json.loads(result.stdout)
    except (ValueError, UnicodeError):
        reply = {}
    if not isinstance(reply, dict):
        reply = {}
    if result.returncode or reply.get("ok") is not True:
        raise Invalid(reply.get("error") or "O instalador administrativo não confirmou a transação.")
    return str(reply.get("warning") or "")


def install_official(plan, auth=authorize, run=adapters.query, mirrors=False, notes=None):
    """Instalar o lote; com `mirrors`, o auxiliar escolhe antes os mirrors mais rápidos.

    Avisos que não são falha do lote vão para `notes`.
    """
    if not plan.targets:
        raise Invalid("Não há transação oficial pronta.")
    problem = ""
    try:
        header = {"targets": plan.targets, "expected": plan.transaction}
        if mirrors:
            header["mirrors"] = True
        note = auth("official", header)
        if notes is not None and isinstance(note, str) and note:
            notes.append(note)
    except Invalid as error:
        problem = str(error)
    try:
        now = installed(run)
    except (Invalid, ValueError):
        now = {}
    records = tuple(Program(name, "concluído", f"Confirmado: {version}.", version=version)
                    if now.get(name) == version else
                    Program(name, "falhou", "Versão prevista não confirmada após transação.")
                    for _, name, version in plan.transaction)
    if not problem and any(row.status not in SUCCESS for row in records):
        problem = "Nem todos os itens da transação foram confirmados no inventário."
    return records, problem


def aur_environment(home):
    return {"PATH": "/usr/bin", "HOME": str(home), "XDG_CONFIG_HOME": str(home / ".config"),
            "XDG_CACHE_HOME": str(home / ".cache"), "LC_ALL": "C.UTF-8", "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": "/dev/null", "GIT_TERMINAL_PROMPT": "0"}


def recipe_version(info, name):
    lines = [line.strip().partition(" = ") for line in info.splitlines() if line.strip()]
    fields = {}
    for key, sep, value in lines:
        if not sep or not value or not re.fullmatch(r"[a-zA-Z0-9_]+", key):
            raise Invalid("Metadados .SRCINFO inválidos.")
        fields.setdefault(key, []).append(value)
    if fields.get("pkgbase") != [name] or fields.get("pkgname") != [name] or any(
        k.split("_")[0] in {"install", "changelog", "provides", "conflicts", "replaces"} for k in fields
    ):
        raise Invalid("Pacote dividido, substituto ou com script de instalação fora da cobertura.")
    for arch in fields.get("arch", ()):
        if arch in {"x86_64", "any"}:
            break
    else:
        raise Invalid("Receita sem arquitetura compatível.")
    if "epoch" in fields or any(len(fields.get(key, ())) != 1 for key in ("pkgver", "pkgrel")):
        raise Invalid("Versão dinâmica ou formato de versão fora da cobertura.")
    version = bridge.token(fields["pkgver"][0] + "-" + fields["pkgrel"][0], bridge.VERSION)
    for field, values in fields.items():
        if field.split("_")[0] != "source":
            continue
        suffix = field.removeprefix("source")
        hashes = fields.get("sha256sums" + suffix, ())
        if len(hashes) != len(values) or any(not re.fullmatch(bridge.DIGEST, h) for h in hashes):
            raise Invalid("Fontes da receita precisam de SHA-256 fixo; SKIP e VCS não são aceitos.")
        for value in values:
            alias, sep, source = value.partition("::")
            filename = r"[A-Za-z0-9][A-Za-z0-9.@_+-]{0,191}"
            if sep and not re.fullmatch(filename, alias):
                raise Invalid("Alias de fonte fora da cobertura.")
            source = source if sep else alias
            if "://" in source:
                remote = urlsplit(source)
                if remote.scheme != "https" or not remote.hostname or remote.username is not None or remote.fragment:
                    raise Invalid("Somente fontes remotas HTTPS sem VCS são aceitas.")
            elif not re.fullmatch(filename, source):
                raise Invalid("Caminho de fonte local fora da cobertura.")
    return version


def fetch_recipe(name, call=command):
    if os.geteuid() == 0:
        raise Invalid("A receita deve ser obtida por um usuário comum.")
    try:
        bridge.token(name)
        with TemporaryDirectory(prefix="configurador-revisao-") as folder:
            base = Path(folder)
            env = aur_environment(base)
            call(["/usr/bin/yay", "-G", "--aur", "--aururl", AUR_URL, name],
                 cwd=base, env=env, timeout=90)
            repo = base / name

            def git(*args):
                return call(["/usr/bin/git", *args], cwd=repo, env=env)

            commit = bridge.token(git("rev-parse", "HEAD").decode().strip(), r"[a-f0-9]{40,64}")
            entries = git("ls-tree", "-rz", commit).split(b"\0")
            if len(entries) > MAX_RECIPE_FILES + 1:
                raise Invalid("Receita grande demais para revisão nesta versão.")
            files = {}
            remaining = MAX_RECIPE
            for entry in filter(None, entries):
                meta, path = entry.decode().split("\t", 1)
                mode, kind, digest = meta.split()
                safe_parts = all(re.fullmatch(r"[a-zA-Z0-9][a-zA-Z0-9.+_@-]{0,127}", p) for p in path.split("/"))
                if (mode not in {"100644", "100755"} or kind != "blob"
                        or not (path in {".SRCINFO", ".gitignore"} or safe_parts)):
                    raise Invalid("Receita com links, submódulos ou caminhos não suportados.")
                bridge.token(digest, r"[a-f0-9]{40,64}")
                size = int(git("cat-file", "-s", digest).decode())
                if not 0 <= size <= remaining:
                    raise Invalid("Receita acima do limite de revisão.")
                blob = git("cat-file", "blob", digest)
                if len(blob) != size:
                    raise Invalid("Receita mudou durante a leitura.")
                remaining -= size
                value = blob.decode("utf-8")
                if any(not (c.isprintable() or c in "\n\t\r") for c in value):
                    raise Invalid("A receita inclui conteúdo não textual ou invisível.")
                files[path] = (int(mode[-3:], 8), value)
            if not {"PKGBUILD", ".SRCINFO"} <= files.keys():
                raise Invalid("Receita incompleta.")
            version = recipe_version(files[".SRCINFO"][1], name)
            return Recipe(name, commit, version, tuple((path, mode, data) for path, (mode, data) in files.items()))
    except (bridge.Refused, ValueError, OSError) as error:
        if isinstance(error, Invalid):
            raise
        raise Invalid("Não foi possível obter uma receita AUR suportada.") from None


def build_recipe(recipe, call=command):
    if os.geteuid() == 0:
        raise Invalid("A construção AUR nunca pode rodar como root.")
    try:
        with TemporaryDirectory(prefix="configurador-build-") as folder:
            base = Path(folder)
            work = base / "recipe"
            work.mkdir()
            env = aur_environment(base)
            for path, mode, blob in recipe.files:
                dest = work / path
                dest.parent.mkdir(parents=True, exist_ok=True)
                dest.write_bytes(blob.encode())
                dest.chmod(mode)
            config = base / "makepkg.conf"
            config.write_bytes(read_regular(Path("/etc/makepkg.conf"), 512 * 1024) + b"\nOPTIONS+=('!debug')\n")
            # Nem -s (instalar dependências), nem -i (instalar o artefato).
            call(["/usr/bin/makepkg", "--config", str(config), "--noconfirm"], cwd=work,
                 env=env, timeout=1200)
            files = list(work.glob("*.pkg.tar.zst"))
            if len(files) != 1:
                raise Invalid("A construção deve gerar exatamente um .pkg.tar.zst.")
            data = read_regular(files[0], bridge.MAX_PACKAGE)
            with TemporaryFile() as stream:
                stream.write(data)
                stream.seek(0)
                paths, dependencies = bridge.inspect_zstd(stream, recipe.name, recipe.version)
            return Artifact(recipe, data, sha256(data).hexdigest(), paths, dependencies)
    except (bridge.Refused, OSError) as error:
        raise Invalid(str(error) if isinstance(error, bridge.Refused) else "Artefato local não pôde ser inspecionado.") from None


def install_aur(artifact, auth=authorize, run=adapters.query):
    name, version = artifact.recipe.name, artifact.recipe.version
    warning = ""
    try:
        auth("aur", {"name": name, "pkgver": version, "sha256": artifact.digest, "size": len(artifact.data)},
             artifact.data)
    except Invalid as error:
        warning = str(error)
    try:
        verified = installed(run).get(name) == version
    except (Invalid, ValueError):
        verified = False
    return Program(name, "concluído" if verified else "falhou",
                   f"Confirmado: {version}." if verified else "Pacote e versão não confirmados.",
                   version=version if verified else ""), warning


def can_apply_settings(items, warnings):
    return not warnings and all(item.status in SUCCESS for item in items)


def require_installed(records, run=adapters.query):
    live = installed(run)
    if any(item.name not in live or (item.version and live[item.name] != item.version) for item in records):
        raise Invalid("Os programas selecionados mudaram desde a verificação. Gere nova prévia pelo preset.")


def with_installed(records, operation, *args):
    if records:
        require_installed(records)
    return operation(*args)
