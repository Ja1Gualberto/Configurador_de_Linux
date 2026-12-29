"""Contratos da etapa de captura. O contexto privado não integra o manifesto."""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Capabilities:
    detect: bool = True
    capture: bool = True
    plan: bool = False
    apply: bool = False
    verify: bool = False


@dataclass(frozen=True)
class Environment:
    distribution: str
    architecture: str
    desktop: str
    session: str
    user: str
    home: str
    tools: dict[str, bool]
    plasma: str

    @property
    def supported(self):
        return (self.distribution in {"arch", "cachyos"} and self.architecture == "x86_64"
                and "KDE" in self.desktop.split(":") and self.session == "wayland"
                and self.plasma.startswith("6."))

    def portable(self):
        return {"distribution": self.distribution, "architecture": self.architecture,
                "desktop": "KDE", "session": self.session, "plasma": self.plasma}


@dataclass(frozen=True)
class Package:
    name: str
    version: str
    origin: str
    repository: str | None


@dataclass
class Inventory:
    environment: Environment
    preferences: dict[str, str] = field(default_factory=dict)
    packages: dict[str, Package] = field(default_factory=dict)
    explicit: set[str] = field(default_factory=set)  # vazio quando o pacman não informa
    resources: dict[str, dict] = field(default_factory=dict)
    warnings: list[str] = field(default_factory=list)
    reference_status: dict[str, tuple[str, str]] = field(default_factory=dict)
    reference_name: str = ""


@dataclass(frozen=True)
class Selection:
    preferences: frozenset[str]
    packages: frozenset[str]
    confirmed_aur: frozenset[str] = frozenset()


LABELS = {"colors": "Esquema de cores", "icons": "Tema de ícones",
          "font": "Fonte geral", "wallpaper": "Papel de parede"}
