import asyncio
import sys
from pathlib import Path

from PySide6.QtWidgets import QApplication
from qasync import QEventLoop

from ui.main_window import MainWindow


def load_stylesheet() -> str:
    """Load application QSS theme."""
    qss_path = Path(__file__).resolve().parent / "styles" / "theme.qss"
    if qss_path.exists():
        return qss_path.read_text(encoding="utf-8")
    return ""


def main() -> None:
    app = QApplication(sys.argv)
    app.setOrganizationName("CodexDesktop")
    app.setOrganizationDomain("local.codex")
    app.setApplicationName("Batch Task Tool")
    app.setStyleSheet(load_stylesheet())

    loop = QEventLoop(app)
    asyncio.set_event_loop(loop)

    window = MainWindow()
    window.show()

    with loop:
        loop.run_forever()


if __name__ == "__main__":
    main()
