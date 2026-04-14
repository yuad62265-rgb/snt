from __future__ import annotations

from collections import deque

from PySide6.QtCore import QTimer, Signal, Slot
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QFrame,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from widgets.log_text_edit import LogTextEdit


class LogPage(QWidget):
    filter_level_changed = Signal(str)
    account_keyword_changed = Signal(str)
    task_keyword_changed = Signal(str)
    clear_logs_requested = Signal()
    export_logs_requested = Signal()
    auto_scroll_toggled = Signal(bool)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._pending_logs: deque[tuple[str, str, str]] = deque()
        self._error_count = 0
        self._build_ui()
        self._connect_signals()
        self._build_flush_timer()
        self._load_demo_logs()

    def _build_ui(self) -> None:
        page_layout = QVBoxLayout(self)
        page_layout.setContentsMargins(10, 8, 10, 10)
        page_layout.setSpacing(10)

        self.filter_bar_widget = QWidget(self)
        filter_layout = QHBoxLayout(self.filter_bar_widget)
        filter_layout.setContentsMargins(12, 10, 12, 10)
        filter_layout.setSpacing(10)

        self.log_level_label = QLabel("日志级别", self.filter_bar_widget)
        self.log_level_combobox = QComboBox(self.filter_bar_widget)
        self.log_level_combobox.addItems(["全部", "INFO", "WARNING", "ERROR", "SUCCESS", "DEBUG"])
        self.log_level_combobox.setFixedWidth(120)

        self.account_keyword_label = QLabel("账号关键字", self.filter_bar_widget)
        self.account_keyword_line_edit = QLineEdit(self.filter_bar_widget)
        self.account_keyword_line_edit.setPlaceholderText("输入手机号或账号标识")
        self.account_keyword_line_edit.setMinimumWidth(220)

        self.task_keyword_label = QLabel("任务关键字", self.filter_bar_widget)
        self.task_keyword_line_edit = QLineEdit(self.filter_bar_widget)
        self.task_keyword_line_edit.setPlaceholderText("输入任务名称")
        self.task_keyword_line_edit.setMinimumWidth(220)

        self.auto_scroll_checkbox = QCheckBox("自动滚动", self.filter_bar_widget)
        self.auto_scroll_checkbox.setChecked(True)

        self.filter_divider = QFrame(self.filter_bar_widget)
        self.filter_divider.setFrameShape(QFrame.Shape.VLine)
        self.filter_divider.setFrameShadow(QFrame.Shadow.Plain)

        self.clear_log_button = QPushButton("清空日志", self.filter_bar_widget)
        self.export_log_button = QPushButton("导出日志", self.filter_bar_widget)

        filter_layout.addWidget(self.log_level_label)
        filter_layout.addWidget(self.log_level_combobox)
        filter_layout.addWidget(self.account_keyword_label)
        filter_layout.addWidget(self.account_keyword_line_edit, 1)
        filter_layout.addWidget(self.task_keyword_label)
        filter_layout.addWidget(self.task_keyword_line_edit, 1)
        filter_layout.addWidget(self.filter_divider)
        filter_layout.addWidget(self.auto_scroll_checkbox)
        filter_layout.addWidget(self.clear_log_button)
        filter_layout.addWidget(self.export_log_button)
        page_layout.addWidget(self.filter_bar_widget)

        self.log_viewer = LogTextEdit(self)
        page_layout.addWidget(self.log_viewer, 1)

        self.statistics_bar_widget = QWidget(self)
        statistics_layout = QHBoxLayout(self.statistics_bar_widget)
        statistics_layout.setContentsMargins(8, 4, 8, 4)
        statistics_layout.setSpacing(18)
        self.total_log_count_label = QLabel("总日志数: 0", self.statistics_bar_widget)
        self.error_count_label = QLabel("错误数: 0", self.statistics_bar_widget)
        self.current_task_count_label = QLabel("当前任务数: 0", self.statistics_bar_widget)
        statistics_layout.addWidget(self.total_log_count_label)
        statistics_layout.addWidget(self.error_count_label)
        statistics_layout.addWidget(self.current_task_count_label)
        statistics_layout.addStretch(1)
        page_layout.addWidget(self.statistics_bar_widget)

    def _connect_signals(self) -> None:
        self.log_level_combobox.currentTextChanged.connect(self.on_filter_level_changed)
        self.account_keyword_line_edit.textChanged.connect(self.on_account_keyword_changed)
        self.task_keyword_line_edit.textChanged.connect(self.on_task_keyword_changed)
        self.clear_log_button.clicked.connect(self.on_clear_logs_requested)
        self.export_log_button.clicked.connect(self.on_export_logs_requested)
        self.auto_scroll_checkbox.toggled.connect(self.on_auto_scroll_toggled)

    def _build_flush_timer(self) -> None:
        self.flush_timer = QTimer(self)
        self.flush_timer.setInterval(120)
        self.flush_timer.timeout.connect(self._flush_pending_logs)
        self.flush_timer.start()

    def _load_demo_logs(self) -> None:
        self.log_viewer.clear()
        self._pending_logs.clear()
        self._error_count = 0
        self.enqueue_runtime_log("INFO", "系统", "界面初始化完成，等待执行任务")
        self._flush_pending_logs()

    def _update_statistics(self) -> None:
        total_count = max(0, self.log_viewer.document().blockCount())
        current_task_count = max(0, total_count - self._error_count)
        self.total_log_count_label.setText(f"总日志数: {total_count}")
        self.error_count_label.setText(f"错误数: {self._error_count}")
        self.current_task_count_label.setText(f"当前任务数: {current_task_count}")

    @Slot(str)
    def on_filter_level_changed(self, level_text: str) -> None:
        self.filter_level_changed.emit(level_text)

    @Slot(str)
    def on_account_keyword_changed(self, keyword: str) -> None:
        self.account_keyword_changed.emit(keyword)

    @Slot(str)
    def on_task_keyword_changed(self, keyword: str) -> None:
        self.task_keyword_changed.emit(keyword)

    @Slot()
    def on_clear_logs_requested(self) -> None:
        self._pending_logs.clear()
        self._error_count = 0
        self.log_viewer.clear()
        self._update_statistics()
        self.clear_logs_requested.emit()

    @Slot()
    def on_export_logs_requested(self) -> None:
        self.export_logs_requested.emit()

    @Slot(bool)
    def on_auto_scroll_toggled(self, checked: bool) -> None:
        self.log_viewer.set_auto_scroll_enabled(checked)
        self.auto_scroll_toggled.emit(checked)

    def enqueue_runtime_log(self, level: str, account: str, message: str) -> None:
        self._pending_logs.append((level, account, message))

    def append_runtime_log(self, level: str, account: str, message: str) -> None:
        self.enqueue_runtime_log(level, account, message)

    def _flush_pending_logs(self) -> None:
        if not self._pending_logs:
            return

        batch: list[tuple[str, str, str]] = []
        while self._pending_logs and len(batch) < 120:
            batch.append(self._pending_logs.popleft())

        for level, account, message in batch:
            if level.upper() == "ERROR":
                self._error_count += 1
            self.log_viewer.append_log(level, account, message)

        self._update_statistics()
