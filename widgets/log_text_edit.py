from __future__ import annotations

from datetime import datetime

from PySide6.QtGui import QTextCursor
from PySide6.QtWidgets import QTextEdit, QWidget


class LogTextEdit(QTextEdit):
    LEVEL_COLORS = {
        "DEBUG": "#8da2bf",
        "INFO": "#d9dde3",
        "SUCCESS": "#41b36f",
        "WARNING": "#e0a23a",
        "ERROR": "#ef6b6b",
    }

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("logTextEdit")
        self.setReadOnly(True)
        self.setAcceptRichText(True)
        self._auto_scroll_enabled = True

    def set_auto_scroll_enabled(self, enabled: bool) -> None:
        self._auto_scroll_enabled = enabled

    def append_log(self, level: str, account: str, message: str) -> None:
        timestamp = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        self.append_entry(timestamp, level, account, message)

    def append_entry(self, timestamp: str, level: str, account: str, message: str) -> None:
        level_color = self.LEVEL_COLORS.get(level.upper(), "#d9dde3")
        account_text = account or "-"
        html = (
            f"<span style='color:#7f8a98;'>[{timestamp}]</span> "
            f"<span style='background-color:{self._badge_background(level.upper())};"
            f" color:{level_color}; font-weight:700; padding:2px 6px; border-radius:3px;'>"
            f"[{level.upper()}]</span> "
            f"<span style='color:#78aef7;'>[{account_text}]</span> "
            f"<span style='color:#dde2e8;'>{message}</span>"
        )
        self.append(html)

        if self._auto_scroll_enabled:
            cursor = self.textCursor()
            cursor.movePosition(QTextCursor.MoveOperation.End)
            self.setTextCursor(cursor)

    def set_entries(self, entries) -> None:
        self.setUpdatesEnabled(False)
        try:
            self.clear()
            for entry in entries:
                self.append_entry(
                    entry.timestamp,
                    entry.level,
                    entry.account,
                    entry.message,
                )
        finally:
            self.setUpdatesEnabled(True)

    def _badge_background(self, level: str) -> str:
        return {
            "DEBUG": "#2a3644",
            "INFO": "#353d46",
            "SUCCESS": "#203a2b",
            "WARNING": "#43351f",
            "ERROR": "#452829",
        }.get(level, "#353d46")
