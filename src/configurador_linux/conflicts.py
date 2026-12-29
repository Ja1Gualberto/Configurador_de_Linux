"""Conflitos que a prévia do pacman não mostra: ele só os pergunta ao instalar."""

import re

from .security import Invalid

FIELDS = ("Name", "Version", "Provides", "Conflicts With")


def parse(output):
    """Blocos de `pacman -Qi`/`-Si` (LC_ALL=C) como {nome: (versão, fornece, conflita)}."""
    packages = {}
    for block in output.split("\n\n"):
        fields, key = {}, None
        for line in block.splitlines():
            head, separator, value = line.partition(" : ")
            if separator and not line[0].isspace():
                key, line = head.strip(), value
            if key in FIELDS:
                fields.setdefault(key, []).extend(line.split())
        if fields.get("Name") and fields.get("Version"):
            packages[fields["Name"][0]] = (
                fields["Version"][0],
                *(tuple(v for v in fields.get(field, ()) if v != "None") for field in FIELDS[2:]))
    return packages


class Checker:
    def __init__(self, run):
        self.run, self.local, self.remote = run, None, {}
        self.orders, self.last = {}, None

    def find(self, transaction):
        """Primeiro par em conflito que a transação criaria, ou None."""
        try:
            if self.local is None:
                self.local = parse(self.run("pacman", "-Qi", timeout=100))
            missing = [f"{repo}/{name}" for repo, name, _ in transaction if (repo, name) not in self.remote]
            if missing:
                found = parse(self.run("pacman", "-Si", *missing, timeout=100))
                for repo, name, _ in transaction:
                    if f"{repo}/{name}" in missing and name in found:
                        self.remote[repo, name] = found[name]
            changed = {name: self.remote[repo, name] for repo, name, _ in transaction if (repo, name) in self.remote}
            after = {**self.local, **changed}
            return self._pair(after, changed)
        except Invalid:
            return None  # sem metadados, o auxiliar administrativo continua recusando o conflito

    def _pair(self, after, changed):
        names = {}  # nome fornecido -> [(pacote, versão fornecida)]
        for package, (version, provides, _) in after.items():
            names.setdefault(package, []).append((package, version))
            for spec in provides:
                name, _, offered = spec.partition("=")
                names.setdefault(name, []).append((package, offered))
        for package, (_, _, conflicts) in after.items():
            for spec in conflicts:
                name, operator, wanted = re.match(r"([^<>=:]+)(<=|>=|=|<|>)?(.*?)(?::|$)", spec).groups()
                for other, offered in names.get(name, ()):
                    if other == package or not (package in changed or other in changed):
                        continue
                    if not operator or offered and self._satisfies(offered, operator, wanted):
                        return package, other
        return None

    def _satisfies(self, offered, operator, wanted):
        if (offered, wanted) not in self.orders:
            self.orders[offered, wanted] = int(self.run("vercmp", offered, wanted))
        order = self.orders[offered, wanted]
        return {"<": order < 0, "<=": order <= 0, "=": order == 0, ">=": order >= 0, ">": order > 0}[operator]
