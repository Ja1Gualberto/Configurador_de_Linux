"""Observar o tema efetivo em um cliente Qt novo, sem abrir janelas."""

import json

from PySide6.QtGui import QFontDatabase, QIcon
from PySide6.QtWidgets import QApplication


def main():
    app = QApplication([])
    print(json.dumps({
        "platform": app.platformName(), "screens": len(app.screens()),
        "icons": QIcon.themeName(), "icon_paths": QIcon.themeSearchPaths(),
        "font": app.font().toString(), "families": QFontDatabase.families(),
    }))


if __name__ == "__main__":
    main()
