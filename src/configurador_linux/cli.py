"""Interface de terminal sobre os mesmos serviços de captura, perfis, aplicação e Git."""

import argparse
import os
from pathlib import Path
import sys

from . import application, comparison, git_history, profiles, programs, references, services, storage
from .core import Selection
from .kde_apply import Destination
from .live import ADAPTERS as LIVE
from .module_adapters import MANAGED_FILES
from .module_specs import ALL_LABELS, display_value, split_item_id
from .security import Invalid


def _split_removals(items):
    kde_rem = []
    mod_rem = {}
    for item_id in items:
        mod, key = split_item_id(item_id)
        if mod == "kde":
            kde_rem.append(key)
        else:
            mod_rem.setdefault(mod, []).append(key)
    return kde_rem, mod_rem


def _confirm(prompt, auto_yes, stdin, out):
    if auto_yes:
        return True
    if stdin is None or not getattr(stdin, "isatty", lambda: False)():
        raise Invalid("Confirmação explícita obrigatória (use --yes após revisar a prévia).")
    print(f"{prompt} [s/N]: ", end="", file=out, flush=True)
    answer = stdin.readline().strip().casefold()
    return answer in {"s", "sim", "y", "yes"}


def _discover_inventory(discover_fn):
    backend = os.getenv("XDG_SESSION_TYPE", "")
    return discover_fn("", "", 0, backend)


def _select_from_resolved(resolved, prefs_arg, all_prefs, pkgs_arg, all_pkgs):
    eff = resolved.effective
    flat = profiles.flatten_modules(eff)
    if all_prefs:
        selected_prefs = frozenset(flat.keys())
    elif prefs_arg:
        selected_prefs = frozenset(prefs_arg)
    else:
        selected_prefs = frozenset()

    if all_pkgs:
        selected_pkgs = frozenset(item["name"] for item in eff["programs"])
    elif pkgs_arg:
        selected_pkgs = frozenset(pkgs_arg)
    else:
        selected_pkgs = frozenset()

    if not selected_prefs and not selected_pkgs:
        raise Invalid("Selecione preferências (--pref/--all-prefs) ou programas (--program/--all-programs).")
    return profiles.apply_runtime_choices(
        resolved,
        profiles.RuntimeChoices(preferences=selected_prefs, packages=selected_pkgs),
    )


def _cmd_diagnose(args, discover_fn, _dest, _stdin, out, _err):
    inv = _discover_inventory(discover_fn)
    if args.reference:
        ref_doc = storage.load_resolved(Path(args.reference)).effective
        baseline = references.from_preset(ref_doc, name=f"Referência ({Path(args.reference).name})")
        references.compare_inventory(inv, baseline=baseline)
    env = inv.environment
    tools = ", ".join(f"{k}: {'sim' if v else 'ausente'}" for k, v in env.tools.items())
    print(f"Distribuição: {env.distribution} / {env.architecture}", file=out)
    print(f"Desktop: {env.desktop} / {env.session} · Plasma: {env.plasma or 'não detectado'}", file=out)
    print(f"Somente neste diagnóstico: usuário {env.user}, pasta pessoal {env.home}", file=out)
    print(f"Ferramentas: {tools}", file=out)
    print(f"{len(inv.preferences)} preferências; {len(inv.packages)} pacotes.", file=out)
    print(references.format_report(inv), file=out)
    for key, value in inv.preferences.items():
        mod = "kde" if ":" not in key else key.split(":", 1)[0]
        ref_st, ref_val = inv.reference_status.get(key, ("sem_referencia", ""))
        ref_note = (
            f" [difere do padrão: {ref_val}]" if ref_st == "diferente_referencia"
            else " [igual ao padrão]" if ref_st == "igual_referencia"
            else " [sem referência]"
        )
        print(f"  [{mod}] {key} ({ALL_LABELS.get(key, key)}): {display_value(key, value)}{ref_note}", file=out)
    if args.list_packages:
        for name, pkg in sorted(inv.packages.items()):
            print(f"  [pkg] {name} {pkg.version} ({pkg.repository or pkg.origin})", file=out)
    for warning in inv.warnings:
        print(f"Aviso: {warning}", file=out)
    return 0


def _cmd_capture(args, discover_fn, _dest, stdin, out, _err):
    inv = _discover_inventory(discover_fn)
    prefs = frozenset(inv.preferences.keys()) if args.all_prefs else frozenset(args.pref)
    pkgs = frozenset(args.program)
    aur = frozenset(args.aur)
    if not (prefs or pkgs):
        raise Invalid("Selecione ao menos uma preferência ou um programa para capturar.")
    selection = Selection(prefs, pkgs, aur)
    if args.base and not args.profile:
        raise Invalid("Informe --profile ao usar --base.")
    if args.profile:
        rem_kde, rem_mods = _split_removals(args.remove_pref)
        preset = services.review_profile(
            inv, selection, profile=args.profile, base=args.base,
            removals_kde=rem_kde, removals_programs=args.remove_program,
            removals_modules=rem_mods or None,
        )
    else:
        preset = services.review(inv, selection)
    print(f"Preset preparado (esquema v{preset['schema_version']}): "
          f"{len(profiles.flatten_modules(preset))} preferência(s), {len(preset['programs'])} programa(s).", file=out)
    if not _confirm(f"Exportar novo preset em {args.output}?", args.yes, stdin, out):
        print("Exportação cancelada.", file=out)
        return 1
    storage.export(Path(args.output), preset)
    print(f"Preset exportado em {args.output}", file=out)
    return 0


def _cmd_resolve(args, _discover, _dest, _stdin, out, _err):
    resolved = storage.load_resolved(Path(args.preset))
    if args.pref or args.program or args.exclude_pref or args.exclude_program:
        sel_prefs, sel_pkgs, chosen = profiles.apply_runtime_choices(
            resolved,
            profiles.RuntimeChoices(
                preferences=frozenset(args.pref) if args.pref else None,
                packages=frozenset(args.program) if args.program else None,
                exclude_preferences=frozenset(args.exclude_pref),
                exclude_packages=frozenset(args.exclude_program),
            ),
        )
        print(profiles.format_summary(resolved), file=out)
        print(f"Após escolhas da execução: {len(sel_prefs)} preferência(s), {len(sel_pkgs)} programa(s).", file=out)
        effective_out = chosen
    else:
        print(profiles.format_summary(resolved), file=out)
        effective_out = resolved.effective
    if args.output_effective:
        storage.export(Path(args.output_effective), effective_out)
        print(f"Preset efetivo exportado em {args.output_effective}", file=out)
    return 0


def _cmd_diff(args, _discover, _dest, _stdin, out, _err):
    if args.effective:
        before = storage.load_resolved(Path(args.before)).effective
        after = storage.load_resolved(Path(args.after)).effective
    else:
        before = storage.load(Path(args.before))
        after = storage.load(Path(args.after))
    diff = comparison.diff_presets(before, after)
    print(comparison.format_diff(diff), file=out)
    return 0


def _cmd_recapture(args, discover_fn, _dest, stdin, out, _err):
    path = Path(args.preset)
    prev_doc, prev_raw = storage.load_raw(path)
    inv = _discover_inventory(discover_fn)
    base_sel, missing = services.selection_from_preset(inv, prev_doc)
    for note in missing:
        print(f"Aviso: {note}", file=out)
    prefs = base_sel.preferences | frozenset(args.pref)
    pkgs = base_sel.packages | frozenset(args.program)
    aur = (base_sel.confirmed_aur | frozenset(args.aur)) & pkgs
    selection = Selection(prefs, pkgs, aur)
    rem_kde, rem_mods = _split_removals(args.remove_pref) if args.remove_pref else (None, None)
    new_doc, diff = comparison.recapture(
        inv, selection, prev_doc,
        profile=args.profile, base=args.base,
        removals_kde=rem_kde, removals_programs=args.remove_program or None,
        removals_modules=rem_mods,
    )
    print(comparison.format_diff(diff, title=f"Diferenças em relação a {path.name}"), file=out)
    if args.output:
        if not _confirm(f"Exportar nova versão em {args.output}?", args.yes, stdin, out):
            print("Exportação cancelada.", file=out)
            return 1
        storage.export(Path(args.output), new_doc)
        print(f"Nova versão exportada em {args.output}", file=out)
        return 0
    if not diff.changed:
        print("Nenhuma alteração a gravar.", file=out)
        return 0
    if not _confirm(f"Atualizar {path} (sem commit automático no Git)?", args.yes, stdin, out):
        print("Atualização cancelada.", file=out)
        return 1
    storage.update(path, prev_raw, new_doc)
    print(f"Preset atualizado localmente: {path}", file=out)
    return 0


def _cmd_history(args, _discover, _dest, _stdin, out, _err):
    entries = git_history.history(Path(args.preset), limit=args.limit)
    if not entries:
        print("Nenhuma revisão encontrada para este preset no histórico Git.", file=out)
        return 0
    for entry in entries:
        print(f"{entry.short}  {entry.date}  {entry.subject}", file=out)
    return 0


def _cmd_compare_git(args, _discover, _dest, _stdin, out, _err):
    diff = git_history.compare(Path(args.preset), args.rev_a, args.rev_b)
    target = args.rev_b or "estado atual no disco"
    print(comparison.format_diff(diff, title=f"Comparação {args.rev_a} -> {target}"), file=out)
    return 0


def _cmd_commit_git(args, _discover, _dest, stdin, out, _err):
    path = Path(args.preset)
    if not _confirm(f"Registrar apenas {path.name} no Git local (sem push)?", args.yes, stdin, out):
        print("Commit cancelado.", file=out)
        return 1
    commit_hash = git_history.commit_preset(path, args.message, init_if_needed=args.init)
    print(f"Commit local registrado: {commit_hash}", file=out)
    return 0


def _print_preference_plan(proposal, out):
    for item in proposal.items:
        mod = "kde" if ":" not in item.key else item.key.split(":", 1)[0]
        detail = f" — {item.detail}" if item.detail else ""
        print(f"  [{mod}] {ALL_LABELS.get(item.key, item.key)}: {item.status} "
              f"({display_value(item.key, item.current) or '-'} -> "
              f"{display_value(item.key, item.desired) or '-'}){detail}", file=out)
    for warning in proposal.warnings:
        print(f"Aviso: {warning}", file=out)


def _cmd_plan(args, _discover, destination, _stdin, out, _err):
    resolved = storage.load_resolved(Path(args.preset))
    print(profiles.format_summary(resolved), file=out)
    sel_prefs, sel_pkgs, chosen = _select_from_resolved(
        resolved, args.pref, args.all_prefs, args.program, args.all_programs
    )
    if sel_pkgs:
        pkg_plan = programs.make_plan(destination, chosen, sel_pkgs)
        print("Prévia de programas (somente leitura):", file=out)
        for item in pkg_plan.items:
            print(f"  [pkg] {item.name}: {item.status} — {item.detail}", file=out)
        for repo, name, version in pkg_plan.transaction:
            kind = "Atualizar" if name in pkg_plan.upgrades else "Instalar"
            print(f"  [transação] {kind} {repo}/{name} {version}", file=out)
        for warning in pkg_plan.warnings:
            print(f"Aviso: {warning}", file=out)
    if sel_prefs:
        pref_preset = {**chosen, "programs": []} if sel_pkgs else chosen
        pref_plan = application.plan(destination, pref_preset, sel_prefs)
        print("Prévia de preferências KDE (somente leitura):", file=out)
        _print_preference_plan(pref_plan, out)
    return 0


def _cmd_apply(args, _discover, destination, stdin, out, _err):
    resolved = storage.load_resolved(Path(args.preset))
    print(profiles.format_summary(resolved), file=out)
    sel_prefs, sel_pkgs, chosen = _select_from_resolved(
        resolved, args.pref, args.all_prefs, args.program, args.all_programs
    )
    package_records = ()
    if sel_pkgs:
        pkg_plan = programs.make_plan(destination, chosen, sel_pkgs)
        records = {
            item.name: programs.Program(item.name, "aguarda decisão", item.detail)
            if item.status in ("oficial", "aur") else item
            for item in pkg_plan.items
        }
        errors = {}
        print("Prévia de programas:", file=out)
        for item in pkg_plan.items:
            print(f"  [pkg] {item.name}: {item.status} — {item.detail}", file=out)
        aur_items = [item for item in pkg_plan.items if item.status == "aur"]
        batch = pkg_plan
        mirrors = True  # só antes do primeiro lote
        while batch.transaction:
            print("Transação oficial prevista:", file=out)
            for repo, name, version in batch.transaction:
                kind = "Atualizar" if name in batch.upgrades else "Instalar"
                print(f"  {kind} {repo}/{name} {version}", file=out)
            question = "Autorizar transação oficial no pacman?"
            if mirrors:
                question = "Autorizar escolher os mirrors mais rápidos e a transação oficial no pacman?"
            if not _confirm(question, args.allow_official, stdin, out):
                errors["Pacman"] = "Transação oficial recusada pelo usuário."
                break
            notes = []
            done_rows, warning = programs.install_official(batch, mirrors=mirrors, notes=notes)
            mirrors = False
            for note in notes:
                print(note, file=out)
            expected = {item.name for item in batch.items if item.status == "oficial"}
            records.update({row.name: row for row in done_rows if row.name in expected})
            if warning:
                errors["Pacman"] = warning
                break
            if not any(item.status == "próximo lote" for item in batch.items):
                break
            batch = programs.make_plan(destination, chosen, sel_pkgs)
            for line in batch.warnings:
                print(line, file=out)
        for item in aur_items:
            recipe = programs.fetch_recipe(item.name)
            print(f"Receita AUR {recipe.name} {recipe.version} (commit {recipe.commit}):", file=out)
            for file_path, mode, content in recipe.files:
                print(f"==== {file_path} ({mode:04o}) ====\n{content}", file=out)
            if not _confirm(f"Autorizar construção sem root de {recipe.name}?", args.allow_aur_build, stdin, out):
                errors[item.name] = "Construção AUR recusada."
                continue
            artifact = programs.build_recipe(recipe)
            print(f"Artefato {recipe.name} {recipe.version} SHA-256: {artifact.digest}", file=out)
            if not _confirm(f"Autorizar instalação do artefato {recipe.name}?", args.allow_aur_install, stdin, out):
                errors[item.name] = "Instalação AUR recusada."
                continue
            aur_item, warning = programs.install_aur(artifact)
            records[aur_item.name] = aur_item
            if warning:
                errors[item.name] = warning
        package_records = tuple(records.values())
        for row in package_records:
            print(f"Resultado programa {row.name}: {row.status} — {row.detail}", file=out)
        for key, err in errors.items():
            print(f"Erro {key}: {err}", file=out)
        if sel_prefs and not programs.can_apply_settings(package_records, errors):
            raise Invalid("Preferências bloqueadas: nem todos os programas selecionados foram confirmados.")
        if not sel_prefs and not programs.can_apply_settings(package_records, errors):
            return 1

    if sel_prefs:
        pref_preset = {**chosen, "programs": []} if sel_pkgs else chosen
        pref_plan = programs.with_installed(package_records, application.plan, destination, pref_preset, sel_prefs)
        print("Prévia de preferências KDE:", file=out)
        _print_preference_plan(pref_plan, out)
        pending = frozenset(item.key for item in pref_plan.items if item.status == "decisão")
        if not pending:
            print("Nenhuma mudança pendente nas preferências.", file=out)
            return 0
        if not _confirm("Aplicar alterações pendentes nas preferências?", args.yes, stdin, out):
            print("Aplicação de preferências cancelada; estado atual preservado.", file=out)
            return 1
        report = programs.with_installed(package_records, application.execute, destination, pref_plan, pending)
        for item in report.items:
            detail = f" — {item.detail}" if item.detail else ""
            print(f"  {ALL_LABELS.get(item.key, item.key)}: {item.status}{detail}", file=out)
        if report.backup:
            print(f"Backup privado: {report.backup}", file=out)
        if report.warning:
            print(f"Aviso: {report.warning}", file=out)
    return 0


def _cmd_backups(_args, _discover, destination, _stdin, out, _err):
    ids = destination.backups.list()
    print(f"Diretório de backups: {destination.backups.root}", file=out)
    if not ids:
        print("Nenhum backup privado disponível.", file=out)
        return 0
    for identifier in ids:
        print(f"  {identifier}", file=out)
    return 0


def _cmd_restore(args, _discover, destination, stdin, out, _err):
    proposal = application.recovery(destination, args.backup_id)
    for item in proposal.items:
        detail = f" — {item.detail}" if item.detail else ""
        print(f"  [restore] {item.key}: {item.status}{detail}", file=out)
    available = frozenset(item.key for item in proposal.items if item.status == "decisão")
    chosen = frozenset(args.item) if args.item else available
    if not chosen <= available:
        raise Invalid("Item selecionado não está disponível para restauração neste backup.")
    if not chosen:
        print("Nenhum item pendente para restaurar.", file=out)
        return 0
    if chosen & proposal.conflicts and not args.replace_conflicts:
        raise Invalid("Conflitos detectados; use --replace-conflicts após revisar para autorizar substituição.")
    if not _confirm(f"Restaurar {', '.join(sorted(chosen))} do backup {args.backup_id}?", args.yes, stdin, out):
        print("Restauração cancelada.", file=out)
        return 1
    report = application.restore(destination, proposal, chosen, replace_conflicts=args.replace_conflicts)
    for item in report.items:
        detail = f" — {item.detail}" if item.detail else ""
        print(f"  {item.key}: {item.status}{detail}", file=out)
    if report.backup:
        print(f"Backup da restauração: {report.backup}", file=out)
    if report.warning:
        print(f"Aviso: {report.warning}", file=out)
    return 0


def build_parser():
    parser = argparse.ArgumentParser(
        prog="configurador-linux-cli",
        description="Configurador de Linux — captura, perfis, comparação, histórico Git e aplicação via terminal.",
    )
    sub = parser.add_subparsers(dest="command", required=True)

    p = sub.add_parser("diagnose", help="Diagnostica ambiente, preferências e pacotes.")
    p.add_argument("--list-packages", action="store_true", help="Lista pacotes inventariados.")
    p.add_argument("--reference", help="Preset de referência compatível para comparação.")
    p.set_defaults(handler=_cmd_diagnose)

    p = sub.add_parser("capture", help="Captura preferências/programas e exporta novo preset.")
    p.add_argument("-o", "--output", required=True, help="Caminho novo .json para exportação.")
    p.add_argument("--pref", action="append", default=[], choices=sorted(ALL_LABELS), help="Preferência suportada.")
    p.add_argument("--all-prefs", action="store_true", help="Inclui todas as preferências detectadas.")
    p.add_argument("--program", action="append", default=[], help="Programa instalado a incluir.")
    p.add_argument("--aur", action="append", default=[], help="Confirma origem AUR de pacote externo.")
    p.add_argument("--profile", help="Nome do perfil/variação (gera preset v2).")
    p.add_argument("--base", help="Caminho relativo de preset base para v2.")
    p.add_argument("--remove-pref", action="append", default=[], choices=sorted(ALL_LABELS))
    p.add_argument("--remove-program", action="append", default=[])
    p.add_argument("-y", "--yes", action="store_true", help="Confirma exportação sem prompt interativo.")
    p.set_defaults(handler=_cmd_capture)

    p = sub.add_parser("resolve", help="Compõe base -> variação e exibe o preset efetivo.")
    p.add_argument("preset", help="Caminho do preset v1 ou v2.")
    p.add_argument("--pref", action="append", default=[], choices=sorted(ALL_LABELS))
    p.add_argument("--program", action="append", default=[])
    p.add_argument("--exclude-pref", action="append", default=[], choices=sorted(ALL_LABELS))
    p.add_argument("--exclude-program", action="append", default=[])
    p.add_argument("--output-effective", help="Exporta o preset efetivo materializado (novo arquivo .json).")
    p.set_defaults(handler=_cmd_resolve)

    p = sub.add_parser("diff", help="Compara dois presets JSON.")
    p.add_argument("before")
    p.add_argument("after")
    p.add_argument("--effective", action="store_true", help="Resolve heranças antes de comparar.")
    p.set_defaults(handler=_cmd_diff)

    p = sub.add_parser("recapture", help="Recaptura estado atual contra preset existente e mostra diferenças.")
    p.add_argument("preset", help="Preset existente de referência.")
    p.add_argument("--pref", action="append", default=[], choices=sorted(ALL_LABELS))
    p.add_argument("--program", action="append", default=[])
    p.add_argument("--aur", action="append", default=[])
    p.add_argument("--profile")
    p.add_argument("--base")
    p.add_argument("--remove-pref", action="append", default=[], choices=sorted(ALL_LABELS))
    p.add_argument("--remove-program", action="append", default=[])
    p.add_argument("-o", "--output", help="Exporta como novo arquivo em vez de atualizar o original.")
    p.add_argument("-y", "--yes", action="store_true", help="Confirma gravação após exibir diferenças.")
    p.set_defaults(handler=_cmd_recapture)

    p = sub.add_parser("history", help="Lista revisões locais no Git para um arquivo de preset.")
    p.add_argument("preset")
    p.add_argument("--limit", type=int, default=20)
    p.set_defaults(handler=_cmd_history)

    p = sub.add_parser("compare-git", help="Compara revisões do preset no Git local.")
    p.add_argument("preset")
    p.add_argument("rev_a")
    p.add_argument("rev_b", nargs="?", default=None)
    p.set_defaults(handler=_cmd_compare_git)

    p = sub.add_parser("commit-git", help="Registra explicitamente um único .json validado no Git local (sem push).")
    p.add_argument("preset")
    p.add_argument("-m", "--message", required=True)
    p.add_argument("--init", action="store_true", help="Inicializa repositório Git local se necessário.")
    p.add_argument("-y", "--yes", action="store_true")
    p.set_defaults(handler=_cmd_commit_git)

    p = sub.add_parser("plan", help="Mostra preset efetivo e prévia sem alterar o destino.")
    p.add_argument("preset")
    p.add_argument("--pref", action="append", default=[], choices=sorted(ALL_LABELS))
    p.add_argument("--all-prefs", action="store_true")
    p.add_argument("--program", action="append", default=[])
    p.add_argument("--all-programs", action="store_true")
    p.set_defaults(handler=_cmd_plan)

    p = sub.add_parser("apply", help="Aplica preferências e/ou programas com revisão e autorização explícita.")
    p.add_argument("preset")
    p.add_argument("--pref", action="append", default=[], choices=sorted(ALL_LABELS))
    p.add_argument("--all-prefs", action="store_true")
    p.add_argument("--program", action="append", default=[])
    p.add_argument("--all-programs", action="store_true")
    p.add_argument("--allow-official", action="store_true")
    p.add_argument("--allow-aur-build", action="store_true")
    p.add_argument("--allow-aur-install", action="store_true")
    p.add_argument("-y", "--yes", action="store_true")
    p.set_defaults(handler=_cmd_apply)

    p = sub.add_parser("backups", help="Lista backups privados deste usuário.")
    p.set_defaults(handler=_cmd_backups)

    p = sub.add_parser("restore", help="Prévia e restauração de backup privado.")
    p.add_argument("backup_id")
    restore_choices = tuple(sorted({"kdeglobals", "wallpaper"} | MANAGED_FILES | LIVE.keys()))
    p.add_argument("--item", action="append", default=[], choices=restore_choices)
    p.add_argument("--replace-conflicts", action="store_true")
    p.add_argument("-y", "--yes", action="store_true")
    p.set_defaults(handler=_cmd_restore)

    return parser


def main(argv=None, *, discover=services.discover, destination=None, stdin=None, stdout=None, stderr=None):
    out = stdout or sys.stdout
    err = stderr or sys.stderr
    inp = stdin if stdin is not None else sys.stdin
    if os.geteuid() == 0:
        print("Execute como usuário comum.", file=err)
        return 1
    parser = build_parser()
    try:
        args = parser.parse_args(argv)
    except SystemExit as exc:
        return int(exc.code)
    dest = destination if destination is not None else Destination()
    try:
        return args.handler(args, discover, dest, inp, out, err)
    except FileExistsError:
        print("O destino já existe. Escolha outro nome.", file=err)
        return 1
    except Invalid as error:
        print(str(error), file=err)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
