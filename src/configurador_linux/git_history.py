"""Histórico e comparação local em Git; sem commits automáticos nem publicação remota."""

from dataclasses import dataclass
import os
from pathlib import Path
import re
import subprocess

from . import comparison, presets, storage
from .security import MAX_JSON, SECRET, Invalid, directory, text

REVISION = r"(?!.*(?:\.\.|@\{|[:\\\s]))(?!-)[A-Za-z0-9._~^/-]{1,128}"
COMMIT_MESSAGE = r"[^\x00-\x1f\x7f]{1,200}"
MAX_LOG_BYTES = 512 * 1024


@dataclass(frozen=True)
class CommitEntry:
    commit: str
    short: str
    date: str
    subject: str


def _git_env():
    return {
        "PATH": os.environ.get("PATH", "/usr/bin:/bin"),
        "HOME": os.environ.get("HOME", "/tmp"),
        "LC_ALL": "C.UTF-8",
        "GIT_TERMINAL_PROMPT": "0",
        "GIT_PAGER": "cat",
    }


def _run_git(args, *, cwd, max_bytes=MAX_LOG_BYTES, timeout=15):
    try:
        result = subprocess.run(
            ["git", "--no-pager", *args],
            cwd=str(cwd),
            env=_git_env(),
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            check=True,
        )
    except (OSError, subprocess.SubprocessError) as error:
        if isinstance(error, subprocess.CalledProcessError) and error.stderr:
            msg = error.stderr.decode("utf-8", errors="replace").strip()
            if "not a git repository" in msg.lower():
                raise Invalid("O arquivo não está em um repositório Git.") from None
        raise Invalid("Operação Git local indisponível ou recusada.") from None
    if len(result.stdout) > max_bytes:
        raise Invalid("Saída do Git acima do limite permitido.")
    return result.stdout


def _validate_target(preset_path):
    path = Path(preset_path)
    if path.suffix != ".json":
        raise Invalid("Somente arquivos de preset .json são suportados no histórico Git.")
    if not path.is_absolute():
        path = Path.cwd() / path
    # Fixa o diretório pai sem seguir symlinks antes de consultar o Git.
    with directory(path.parent) as parent_fd:
        try:
            fd = os.open(path.name, os.O_RDONLY | os.O_NONBLOCK | os.O_NOFOLLOW, dir_fd=parent_fd)
        except FileNotFoundError:
            raise Invalid("Arquivo de preset não encontrado.") from None
        os.close(fd)
    return path


def repo_info(preset_path, run=_run_git):
    path = _validate_target(preset_path)
    top = run(["rev-parse", "--show-toplevel"], cwd=path.parent).decode("utf-8").strip()
    if not top:
        raise Invalid("Repositório Git não identificado.")
    root = Path(top)
    try:
        rel = path.relative_to(root)
    except ValueError:
        # Fallback caso o path tenha vindo com alias resolvido de forma equivalente no caminho pai.
        try:
            rel = path.resolve().relative_to(root.resolve())
        except ValueError:
            raise Invalid("O preset está fora da raiz do repositório Git.") from None
    return root, rel.as_posix()


def history(preset_path, *, limit=20, run=_run_git):
    if type(limit) is not int or not 1 <= limit <= 200:
        raise Invalid("Limite de histórico inválido.")
    root, rel = repo_info(preset_path, run=run)
    try:
        out = run(
            ["log", f"-n{limit}", "--format=%H%x1f%h%x1f%cI%x1f%s", "--", rel],
            cwd=root,
        ).decode("utf-8")
    except Invalid as error:
        if "não está em um repositório" in str(error):
            raise
        return ()
    entries = []
    for line in out.splitlines():
        if not line:
            continue
        parts = line.split("\x1f", 3)
        if len(parts) != 4:
            continue
        commit, short, date, subject = parts
        if re.fullmatch(r"[0-9a-f]{40,64}", commit):
            entries.append(CommitEntry(commit, short, date, subject))
    return tuple(entries)


def read_revision(preset_path, revision, run=_run_git):
    text(revision, REVISION)
    root, rel = repo_info(preset_path, run=run)
    raw = run(["show", f"{revision}:{rel}"], cwd=root, max_bytes=MAX_JSON)
    # Presets lidos do histórico Git também são tratados como entrada não confiável.
    return presets.parse(raw)


def compare(preset_path, rev_a, rev_b=None, run=_run_git):
    before = read_revision(preset_path, rev_a, run=run)
    after = read_revision(preset_path, rev_b, run=run) if rev_b is not None else storage.load(preset_path)
    return comparison.diff_presets(before, after)


def commit_preset(preset_path, message, *, init_if_needed=False, run=_run_git):
    """Registra explicitamente um único arquivo .json validado no Git local (nunca automático, sem push)."""
    path = _validate_target(preset_path)
    storage.load(path)
    if not isinstance(message, str) or not message.strip() or SECRET.search(message):
        raise Invalid("Mensagem de commit ausente ou contém padrão sensível.")
    clean_message = text(message.strip(), COMMIT_MESSAGE)

    try:
        root, rel = repo_info(path, run=run)
    except Invalid:
        if not init_if_needed:
            raise
        run(["init"], cwd=path.parent)
        root, rel = repo_info(path, run=run)

    staged = run(["diff", "--cached", "--name-only"], cwd=root).decode("utf-8").splitlines()
    if any(item and item != rel for item in staged):
        raise Invalid("Há outras alterações em stage no repositório; limpe ou faça o commit manualmente.")

    run(["add", "--", rel], cwd=root)
    status = run(["status", "--porcelain", "--", rel], cwd=root).decode("utf-8").strip()
    if not status:
        raise Invalid("O arquivo do preset não possui alterações para registrar no Git.")

    run(["commit", "--only", "-m", clean_message, "--", rel], cwd=root)
    head = run(["rev-parse", "HEAD"], cwd=root).decode("utf-8").strip()
    return head
