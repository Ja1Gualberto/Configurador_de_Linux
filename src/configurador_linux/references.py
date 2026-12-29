"""Comparação com uma referência fornecida pelo usuário (RF-03 / CA-02).

Não há padrões embutidos: faltam instalações limpas registradas para sustentá-los.
"""

from dataclasses import dataclass

from .presets import validate
from .profiles import flatten_modules
from .security import Invalid


@dataclass(frozen=True)
class ReferenceBaseline:
    name: str
    distribution: str
    plasma_prefix: str
    defaults: dict[str, str]


def from_preset(doc, *, name="Referência fornecida pelo usuário"):
    validate(doc)
    env = doc["environment"]
    plasma = env["plasma"]
    prefix = plasma.split(".", 1)[0] + "."
    return ReferenceBaseline(
        name=name,
        distribution=env["distribution"],
        plasma_prefix=prefix,
        defaults=flatten_modules(doc),
    )


def _is_compatible(env, baseline):
    return (
        env.distribution == baseline.distribution
        and env.architecture == "x86_64"
        and "KDE" in env.desktop.split(":")
        and env.session == "wayland"
        and env.plasma.startswith(baseline.plasma_prefix)
    )


def compare_inventory(inventory, baseline=None):
    """Compara preferências capturadas com referência compatível sem bloquear ausência (CA-02)."""
    chosen = baseline
    if chosen is None or not _is_compatible(inventory.environment, chosen):
        inventory.reference_name = ""
        inventory.reference_status = {key: ("sem_referencia", "") for key in inventory.preferences}
        msg = "Sem referência compatível disponível; estado capturado sem comparação com padrão."
        if baseline is not None:
            raise Invalid("A referência informada não é compatível com o ambiente atual.")
        if msg not in inventory.warnings:
            inventory.warnings.append(msg)
        return inventory.reference_status

    inventory.reference_name = chosen.name
    statuses = {}
    for key, value in inventory.preferences.items():
        if key not in chosen.defaults:
            statuses[key] = ("sem_referencia", "")
        elif value == chosen.defaults[key]:
            statuses[key] = ("igual_referencia", chosen.defaults[key])
        else:
            statuses[key] = ("diferente_referencia", chosen.defaults[key])
    inventory.reference_status = statuses
    return statuses


def format_report(inventory):
    if not inventory.reference_name:
        return "Referência: nenhuma referência compatível disponível (estado atual apenas capturado)."
    diff = [k for k, (st, _) in inventory.reference_status.items() if st == "diferente_referencia"]
    same = [k for k, (st, _) in inventory.reference_status.items() if st == "igual_referencia"]
    none = [k for k, (st, _) in inventory.reference_status.items() if st == "sem_referencia"]
    return (
        f"Referência: {inventory.reference_name} · "
        f"{len(diff)} diferença(s) confirmada(s), {len(same)} igual(is) ao padrão, {len(none)} sem referência."
    )
