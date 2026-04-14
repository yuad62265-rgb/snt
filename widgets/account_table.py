from __future__ import annotations

import csv
import re
from pathlib import Path

from PySide6.QtCore import QItemSelectionModel, Qt, Signal
from PySide6.QtGui import QAction, QColor
from PySide6.QtWidgets import (
    QAbstractItemView,
    QApplication,
    QCheckBox,
    QFileDialog,
    QHeaderView,
    QHBoxLayout,
    QLabel,
    QMenu,
    QMessageBox,
    QTableWidget,
    QTableWidgetItem,
    QWidget,
)


class AccountIndexWidget(QWidget):
    toggled = Signal(bool)

    def __init__(self, index_text: str, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setObjectName("accountIndexWidget")
        layout = QHBoxLayout(self)
        layout.setContentsMargins(2, 0, 2, 0)
        layout.setSpacing(2)

        self.checkbox = QCheckBox(self)
        self.checkbox.setObjectName("accountRowCheckBox")
        self.index_label = QLabel(index_text, self)
        self.index_label.setObjectName("accountIndexLabel")
        self.index_label.setAlignment(Qt.AlignmentFlag.AlignCenter)

        layout.addWidget(self.checkbox, 0, Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(self.index_label, 1, Qt.AlignmentFlag.AlignCenter)
        self.checkbox.toggled.connect(self.toggled.emit)

    def is_checked(self) -> bool:
        return self.checkbox.isChecked()

    def set_checked(self, checked: bool) -> None:
        self.checkbox.setChecked(checked)

    def set_index_text(self, text: str) -> None:
        self.index_label.setText(text)


class AccountTableWidget(QTableWidget):
    custom_context_action_triggered = Signal(str)
    rows_changed = Signal()

    INDEX_COLUMN = 0
    PHONE_COLUMN = 1
    PASSWORD_COLUMN = 2
    TOKEN_COLUMN = 3
    LOGIN_STATUS_COLUMN = 4
    ACTION_STATUS_COLUMN = 5
    HEADERS = ["序号", "手机号", "密码", "TOKEN", "登录状态", "操作状态"]

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._setup_table()

    def _setup_table(self) -> None:
        self.setColumnCount(len(self.HEADERS))
        self.setHorizontalHeaderLabels(self.HEADERS)
        self.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.setSelectionMode(QAbstractItemView.SelectionMode.ExtendedSelection)
        self.setAlternatingRowColors(True)
        self.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)

        header = self.horizontalHeader()
        header.setSectionResizeMode(QHeaderView.ResizeMode.Interactive)
        header.setSectionResizeMode(self.INDEX_COLUMN, QHeaderView.ResizeMode.Fixed)
        header.setStretchLastSection(True)

        self.setColumnWidth(self.INDEX_COLUMN, 90)
        self.setColumnWidth(self.PHONE_COLUMN, 160)
        self.setColumnWidth(self.PASSWORD_COLUMN, 160)
        self.setColumnWidth(self.TOKEN_COLUMN, 320)
        self.setColumnWidth(self.LOGIN_STATUS_COLUMN, 120)
        self.setColumnWidth(self.ACTION_STATUS_COLUMN, 220)

        self.verticalHeader().setVisible(False)
        self.customContextMenuRequested.connect(self._show_context_menu)

    def load_rows(self, rows: list[list[str]]) -> None:
        self.setRowCount(0)
        self.append_rows(rows)

    def append_rows(self, rows: list[list[str]]) -> None:
        for row_data in rows:
            row_index = self.rowCount()
            self.insertRow(row_index)
            normalized = self._normalize_row_data(row_data)
            for column_index, text in enumerate(normalized):
                if column_index == self.INDEX_COLUMN:
                    self.setItem(row_index, column_index, QTableWidgetItem())
                    widget = AccountIndexWidget(text, self)
                    widget.toggled.connect(self._on_index_toggled)
                    self.setCellWidget(row_index, column_index, widget)
                    widget.set_checked(True)
                else:
                    item = QTableWidgetItem(text)
                    item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
                    self.setItem(row_index, column_index, item)
            self._apply_status_style(row_index)
        self._renumber_rows()
        if rows:
            self.rows_changed.emit()

    def row_payloads(self) -> list[dict[str, str | int]]:
        payloads: list[dict[str, str | int]] = []
        for row in range(self.rowCount()):
            payloads.append(
                {
                    "row": row,
                    "phone": self._cell_text(row, self.PHONE_COLUMN),
                    "password": self._cell_text(row, self.PASSWORD_COLUMN),
                    "token": self._cell_text(row, self.TOKEN_COLUMN),
                }
            )
        return payloads

    def checked_row_payloads(self) -> list[dict[str, str | int]]:
        payloads: list[dict[str, str | int]] = []
        for row in self._checked_rows():
            payloads.append(
                {
                    "row": row,
                    "phone": self._cell_text(row, self.PHONE_COLUMN),
                    "password": self._cell_text(row, self.PASSWORD_COLUMN),
                    "token": self._cell_text(row, self.TOKEN_COLUMN),
                }
            )
        return payloads

    def update_row_status(
        self,
        row: int,
        *,
        password: str | None = None,
        token: str | None = None,
        login_status: str | None = None,
        action_status: str | None = None,
    ) -> None:
        if row < 0 or row >= self.rowCount():
            return
        if password is not None:
            self._set_cell_text(row, self.PASSWORD_COLUMN, password)
        if token is not None:
            self._set_cell_text(row, self.TOKEN_COLUMN, token)
        if login_status is not None:
            self._set_cell_text(row, self.LOGIN_STATUS_COLUMN, login_status)
        if action_status is not None:
            self._set_cell_text(row, self.ACTION_STATUS_COLUMN, action_status)
        self._apply_status_style(row)
        self.rows_changed.emit()

    def paste_from_clipboard(self) -> int:
        text = QApplication.clipboard().text().strip()
        if not text:
            return 0
        rows = self._parse_accounts_text(text)
        if not rows:
            return 0
        self.append_rows(rows)
        return len(rows)

    def delete_current_row(self) -> None:
        if self.currentRow() >= 0:
            self.removeRow(self.currentRow())
            self._renumber_rows()
            self.rows_changed.emit()

    def delete_selected_rows(self) -> None:
        rows = self._checked_rows()
        if not rows and self.selectionModel() is not None:
            rows = [index.row() for index in self.selectionModel().selectedRows()]
        for row in sorted(set(rows), reverse=True):
            self.removeRow(row)
        if rows:
            self._renumber_rows()
            self.rows_changed.emit()

    def clear_all_rows(self) -> None:
        self.setRowCount(0)
        self.rows_changed.emit()

    def export_text_list(self) -> bool:
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "导出文本列表",
            str(Path.home() / "accounts.txt"),
            "Text Files (*.txt)",
        )
        if not file_path:
            return False
        lines = []
        for row in range(self.rowCount()):
            lines.append(
                "----".join(
                    [
                        self._cell_text(row, self.PHONE_COLUMN),
                        self._cell_text(row, self.PASSWORD_COLUMN),
                        self._cell_text(row, self.TOKEN_COLUMN),
                    ]
                ).rstrip("-")
            )
        Path(file_path).write_text("\n".join(lines), encoding="utf-8")
        return True

    def export_table_data(self) -> bool:
        file_path, _ = QFileDialog.getSaveFileName(
            self,
            "导出表格数据",
            str(Path.home() / "accounts.csv"),
            "CSV Files (*.csv)",
        )
        if not file_path:
            return False
        with Path(file_path).open("w", encoding="utf-8-sig", newline="") as file:
            writer = csv.writer(file)
            writer.writerow(self.HEADERS)
            for row in range(self.rowCount()):
                writer.writerow([self._cell_text(row, column) for column in range(self.columnCount())])
        return True

    def _show_context_menu(self, position) -> None:
        menu = QMenu(self)
        actions = [
            ("粘贴账号", "paste_accounts"),
            ("读取登录记录", "load_login_records"),
            ("删除账号", "delete_account"),
            ("清空账号", "clear_accounts"),
            ("删除选中", "delete_selected"),
            ("全选账号", "select_all"),
            ("反选账号", "invert_selection"),
            ("导出文本列表", "export_text_list"),
            ("导出表格数据", "export_table_data"),
        ]
        for text, key in actions:
            action = QAction(text, self)
            action.triggered.connect(lambda checked=False, action_key=key: self._handle_context_action(action_key))
            menu.addAction(action)
        menu.exec(self.viewport().mapToGlobal(position))

    def _handle_context_action(self, action_key: str) -> None:
        if action_key == "paste_accounts":
            count = self.paste_from_clipboard()
            if count == 0:
                QMessageBox.information(self, "提示", "剪贴板中没有可导入的账号数据。")
        elif action_key == "delete_account":
            self.delete_current_row()
        elif action_key == "clear_accounts":
            if self.rowCount() and self._confirm_action("确认清空全部账号吗？"):
                self.clear_all_rows()
        elif action_key == "delete_selected":
            if self._confirm_action("确认删除选中的账号吗？"):
                self.delete_selected_rows()
        elif action_key == "select_all":
            self._set_all_checked(True)
            self.selectAll()
        elif action_key == "invert_selection":
            self._invert_selection()
        elif action_key == "export_text_list":
            self.export_text_list()
        elif action_key == "export_table_data":
            self.export_table_data()
        self.custom_context_action_triggered.emit(action_key)

    def _invert_selection(self) -> None:
        if self.selectionModel() is None:
            return
        for row in range(self.rowCount()):
            widget = self._index_widget(row)
            if widget is not None:
                widget.set_checked(not widget.is_checked())
            if self.selectionModel().isRowSelected(row, self.rootIndex()):
                self.selectionModel().select(
                    self.model().index(row, 0),
                    QItemSelectionModel.SelectionFlag.Deselect | QItemSelectionModel.SelectionFlag.Rows,
                )
            else:
                self.selectRow(row)

    def _set_all_checked(self, checked: bool) -> None:
        for row in range(self.rowCount()):
            widget = self._index_widget(row)
            if widget is not None:
                widget.set_checked(checked)

    def _checked_rows(self) -> list[int]:
        rows: list[int] = []
        for row in range(self.rowCount()):
            widget = self._index_widget(row)
            if widget is not None and widget.is_checked():
                rows.append(row)
        return rows

    def _apply_status_style(self, row: int) -> None:
        for column in (self.LOGIN_STATUS_COLUMN, self.ACTION_STATUS_COLUMN):
            item = self.item(row, column)
            if item is not None:
                self._colorize_status_item(item)

    def _colorize_status_item(self, item: QTableWidgetItem) -> None:
        text = item.text()
        if any(word in text for word in ["成功", "已登录", "空闲", "已获取"]):
            item.setForeground(QColor("#1f8f4d"))
            item.setBackground(QColor("#23392d"))
        elif any(word in text for word in ["失败", "错误", "异常"]):
            item.setForeground(QColor("#d04747"))
            item.setBackground(QColor("#402628"))
        elif any(word in text for word in ["等待", "重试", "待处理", "登录中"]):
            item.setForeground(QColor("#ca7a12"))
            item.setBackground(QColor("#43341f"))
        else:
            item.setForeground(QColor("#d9dde3"))
            item.setBackground(QColor("#252a30"))

    def _normalize_row_data(self, row_data: list[str]) -> list[str]:
        phone = row_data[0].strip() if len(row_data) > 0 else ""
        password = row_data[1].strip() if len(row_data) > 1 else ""
        token = row_data[2].strip() if len(row_data) > 2 else ""
        login_status = row_data[3].strip() if len(row_data) > 3 else "未登录"
        action_status = row_data[4].strip() if len(row_data) > 4 else "待处理"
        return ["0", phone, password, token, login_status, action_status]

    def _parse_accounts_text(self, text: str) -> list[list[str]]:
        rows: list[list[str]] = []
        for raw_line in text.splitlines():
            line = raw_line.strip()
            if not line:
                continue
            segments = [segment.strip() for segment in re.split(r"\t+|,|----|\|", line) if segment.strip()]
            if len(segments) == 1:
                rows.append([segments[0], "", "", "未登录", "待处理"])
            elif len(segments) == 2:
                rows.append([segments[0], segments[1], "", "未登录", "待处理"])
            elif len(segments) == 3:
                rows.append([segments[0], segments[1], segments[2], "未登录", "待处理"])
            else:
                rows.append(segments[:5])
        return rows

    def _renumber_rows(self) -> None:
        for row in range(self.rowCount()):
            widget = self._index_widget(row)
            if widget is not None:
                widget.set_index_text(str(row + 1))

    def _cell_text(self, row: int, column: int) -> str:
        if column == self.INDEX_COLUMN:
            return str(row + 1)
        item = self.item(row, column)
        return item.text() if item is not None else ""

    def _set_cell_text(self, row: int, column: int, text: str) -> None:
        item = self.item(row, column)
        if item is None:
            item = QTableWidgetItem(text)
            item.setTextAlignment(Qt.AlignmentFlag.AlignCenter)
            self.setItem(row, column, item)
        else:
            item.setText(text)

    def _confirm_action(self, message: str) -> bool:
        return (
            QMessageBox.question(
                self,
                "确认",
                message,
                QMessageBox.StandardButton.Yes | QMessageBox.StandardButton.No,
            )
            == QMessageBox.StandardButton.Yes
        )

    def _index_widget(self, row: int) -> AccountIndexWidget | None:
        widget = self.cellWidget(row, self.INDEX_COLUMN)
        return widget if isinstance(widget, AccountIndexWidget) else None

    def _on_index_toggled(self, checked: bool) -> None:
        widget = self.sender()
        if not isinstance(widget, AccountIndexWidget):
            return
        row = self._row_for_index_widget(widget)
        if row < 0:
            return
        if checked:
            self.selectRow(row)
        elif self.selectionModel() is not None:
            self.selectionModel().select(
                self.model().index(row, 0),
                QItemSelectionModel.SelectionFlag.Deselect | QItemSelectionModel.SelectionFlag.Rows,
            )

    def _row_for_index_widget(self, target: AccountIndexWidget) -> int:
        for row in range(self.rowCount()):
            if self.cellWidget(row, self.INDEX_COLUMN) is target:
                return row
        return -1
