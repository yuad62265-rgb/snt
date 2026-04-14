from __future__ import annotations

from PySide6.QtCore import Signal, Slot
from PySide6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from services.settings_service import SettingsService
from widgets.account_table import AccountTableWidget
from widgets.stat_card import StatCard


class HomePage(QWidget):
    start_requested = Signal()
    stop_requested = Signal()
    use_proxy_toggled = Signal(bool)
    schedule_toggled = Signal(bool)
    function_changed = Signal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.settings_service = SettingsService()
        self._is_loading_settings = False
        self._build_ui()
        self._connect_signals()
        self._load_settings()

    def _build_ui(self) -> None:
        page_layout = QVBoxLayout(self)
        page_layout.setContentsMargins(10, 8, 10, 10)
        page_layout.setSpacing(14)

        self.summary_bar = QWidget(self)
        summary_layout = QHBoxLayout(self.summary_bar)
        summary_layout.setContentsMargins(22, 16, 22, 16)
        summary_layout.setSpacing(18)
        self.total_accounts_card = StatCard("总账号数", "0", "neutral", self.summary_bar)
        self.logged_in_accounts_card = StatCard("已登录", "0", "success", self.summary_bar)
        self.pending_accounts_card = StatCard("待处理", "0", "warning", self.summary_bar)
        self.proxy_status_card = StatCard("代理状态", "未启用", "danger", self.summary_bar)
        summary_layout.addWidget(self.total_accounts_card)
        summary_layout.addWidget(self.logged_in_accounts_card)
        summary_layout.addWidget(self.pending_accounts_card)
        summary_layout.addWidget(self.proxy_status_card)
        page_layout.addWidget(self.summary_bar)

        self.table_group_box = QGroupBox("账号列表", self)
        table_layout = QVBoxLayout(self.table_group_box)
        table_layout.setContentsMargins(10, 14, 10, 10)
        self.table_hint_label = QLabel(
            "右键账号表可粘贴账号，也可读取已保存的登录记录。格式：手机号----密码",
            self.table_group_box,
        )
        self.account_table = AccountTableWidget(self)
        table_layout.addWidget(self.table_hint_label)
        table_layout.addWidget(self.account_table, 1)
        page_layout.addWidget(self.table_group_box, 1)

        self.operation_group_box = QGroupBox("操作设置", self)
        operation_layout = QVBoxLayout(self.operation_group_box)
        operation_layout.setContentsMargins(16, 14, 16, 12)
        operation_layout.setSpacing(10)

        self.function_select_combobox = QComboBox(self.operation_group_box)
        self.function_select_combobox.addItems(["登录账号", "领券抽奖"])
        self.function_select_combobox.setFixedWidth(100)

        self.thread_count_spinbox = QSpinBox(self.operation_group_box)
        self.thread_count_spinbox.setRange(1, 999)
        self.thread_count_spinbox.setValue(5)
        self.thread_count_spinbox.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.thread_count_spinbox.setFixedWidth(100)

        self.draw_count_spinbox = QSpinBox(self.operation_group_box)
        self.draw_count_spinbox.setRange(1, 9999)
        self.draw_count_spinbox.setValue(1)
        self.draw_count_spinbox.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.draw_count_spinbox.setFixedWidth(100)

        self.delay_seconds_spinbox = QSpinBox(self.operation_group_box)
        self.delay_seconds_spinbox.setRange(0, 9999)
        self.delay_seconds_spinbox.setValue(0)
        self.delay_seconds_spinbox.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.delay_seconds_spinbox.setFixedWidth(100)

        self.schedule_mode_combobox = QComboBox(self.operation_group_box)
        self.schedule_mode_combobox.addItems(["每天执行", "仅一次"])
        self.schedule_mode_combobox.setFixedWidth(100)

        self.schedule_hour_spinbox = QSpinBox(self.operation_group_box)
        self.schedule_hour_spinbox.setRange(0, 23)
        self.schedule_hour_spinbox.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.schedule_hour_spinbox.setFixedWidth(100)

        self.schedule_minute_spinbox = QSpinBox(self.operation_group_box)
        self.schedule_minute_spinbox.setRange(0, 59)
        self.schedule_minute_spinbox.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.schedule_minute_spinbox.setFixedWidth(100)

        self.schedule_second_spinbox = QSpinBox(self.operation_group_box)
        self.schedule_second_spinbox.setRange(0, 59)
        self.schedule_second_spinbox.setButtonSymbols(QSpinBox.ButtonSymbols.NoButtons)
        self.schedule_second_spinbox.setFixedWidth(100)

        self.use_proxy_checkbox = QCheckBox("使用代理", self.operation_group_box)
        self.schedule_enable_checkbox = QCheckBox("定时启动", self.operation_group_box)

        self.start_button = QPushButton("开始操作", self.operation_group_box)
        self.start_button.setProperty("role", "success")
        self.start_button.setMinimumWidth(132)
        self.start_button.setMinimumHeight(38)

        self.stop_button = QPushButton("结束操作", self.operation_group_box)
        self.stop_button.setProperty("role", "warning")
        self.stop_button.setMinimumWidth(132)
        self.stop_button.setMinimumHeight(38)
        self.stop_button.setEnabled(False)

        top_row = QHBoxLayout()
        top_row.setContentsMargins(0, 0, 0, 0)
        top_row.setSpacing(12)
        top_row.addLayout(self._pair("选择功能", self.function_select_combobox))
        top_row.addLayout(self._pair("线程数", self.thread_count_spinbox))
        top_row.addLayout(self._pair("抽奖次数", self.draw_count_spinbox))
        top_row.addLayout(self._pair("延时/秒", self.delay_seconds_spinbox))
        top_row.addStretch(1)
        top_row.addWidget(self.start_button)
        top_row.addWidget(self.stop_button)

        schedule_row = QHBoxLayout()
        schedule_row.setContentsMargins(0, 0, 0, 0)
        schedule_row.setSpacing(12)
        schedule_row.addWidget(self.use_proxy_checkbox)
        schedule_row.addWidget(self.schedule_enable_checkbox)
        schedule_row.addSpacing(4)
        schedule_row.addLayout(self._pair("模式", self.schedule_mode_combobox, 36))
        schedule_row.addLayout(self._pair("时", self.schedule_hour_spinbox, 20))
        schedule_row.addLayout(self._pair("分", self.schedule_minute_spinbox, 20))
        schedule_row.addLayout(self._pair("秒", self.schedule_second_spinbox, 20))
        schedule_row.addStretch(1)

        operation_layout.addLayout(top_row)
        operation_layout.addLayout(schedule_row)
        page_layout.addWidget(self.operation_group_box)

    def _pair(self, label_text: str, widget: QWidget, label_width: int = 52) -> QHBoxLayout:
        layout = QHBoxLayout()
        layout.setContentsMargins(0, 0, 0, 0)
        layout.setSpacing(4)
        label = QLabel(label_text, self.operation_group_box)
        label.setMinimumWidth(label_width)
        label.setMaximumWidth(label_width)
        layout.addWidget(label)
        layout.addWidget(widget)
        return layout

    def _connect_signals(self) -> None:
        self.start_button.clicked.connect(self.on_start_button_clicked)
        self.stop_button.clicked.connect(self.on_stop_button_clicked)
        self.use_proxy_checkbox.toggled.connect(self.on_use_proxy_toggled)
        self.schedule_enable_checkbox.toggled.connect(self.on_schedule_toggled)
        self.function_select_combobox.currentTextChanged.connect(self.on_function_changed)
        self.thread_count_spinbox.valueChanged.connect(self._save_settings)
        self.draw_count_spinbox.valueChanged.connect(self._save_settings)
        self.function_select_combobox.currentTextChanged.connect(self._save_settings)
        self.delay_seconds_spinbox.valueChanged.connect(self._save_settings)
        self.use_proxy_checkbox.toggled.connect(self._save_settings)
        self.schedule_enable_checkbox.toggled.connect(self._save_settings)
        self.schedule_mode_combobox.currentTextChanged.connect(self._save_settings)
        self.schedule_hour_spinbox.valueChanged.connect(self._save_settings)
        self.schedule_minute_spinbox.valueChanged.connect(self._save_settings)
        self.schedule_second_spinbox.valueChanged.connect(self._save_settings)
        self.account_table.rows_changed.connect(self._refresh_summary_cards)

    def _load_settings(self) -> None:
        self._is_loading_settings = True
        self.thread_count_spinbox.setValue(self.settings_service.value("home/thread_count", 5, int))
        self.draw_count_spinbox.setValue(self.settings_service.value("home/draw_count", 1, int))
        self.function_select_combobox.setCurrentText(self.settings_service.value("home/function_name", "登录账号", str))
        self.delay_seconds_spinbox.setValue(self.settings_service.value("home/delay_seconds", 0, int))
        self.use_proxy_checkbox.setChecked(self.settings_service.value("home/use_proxy", False, bool))
        self.schedule_enable_checkbox.setChecked(self.settings_service.value("home/schedule_enabled", False, bool))
        self.schedule_mode_combobox.setCurrentText(self.settings_service.value("home/schedule_mode", "每天执行", str))
        self.schedule_hour_spinbox.setValue(self.settings_service.value("home/schedule_hour", 0, int))
        self.schedule_minute_spinbox.setValue(self.settings_service.value("home/schedule_minute", 0, int))
        self.schedule_second_spinbox.setValue(self.settings_service.value("home/schedule_second", 0, int))
        self._is_loading_settings = False
        self._refresh_proxy_card()
        self._refresh_summary_cards()

    @Slot()
    def _save_settings(self) -> None:
        if self._is_loading_settings:
            return
        self.settings_service.set_value("home/thread_count", self.thread_count_spinbox.value())
        self.settings_service.set_value("home/draw_count", self.draw_count_spinbox.value())
        self.settings_service.set_value("home/function_name", self.function_select_combobox.currentText())
        self.settings_service.set_value("home/delay_seconds", self.delay_seconds_spinbox.value())
        self.settings_service.set_value("home/use_proxy", self.use_proxy_checkbox.isChecked())
        self.settings_service.set_value("home/schedule_enabled", self.schedule_enable_checkbox.isChecked())
        self.settings_service.set_value("home/schedule_mode", self.schedule_mode_combobox.currentText())
        self.settings_service.set_value("home/schedule_hour", self.schedule_hour_spinbox.value())
        self.settings_service.set_value("home/schedule_minute", self.schedule_minute_spinbox.value())
        self.settings_service.set_value("home/schedule_second", self.schedule_second_spinbox.value())

    @Slot()
    def on_start_button_clicked(self) -> None:
        self.start_requested.emit()

    @Slot()
    def on_stop_button_clicked(self) -> None:
        self.stop_requested.emit()

    @Slot(bool)
    def on_use_proxy_toggled(self, checked: bool) -> None:
        self._refresh_proxy_card()
        self.use_proxy_toggled.emit(checked)

    @Slot(bool)
    def on_schedule_toggled(self, checked: bool) -> None:
        self.schedule_toggled.emit(checked)

    @Slot(str)
    def on_function_changed(self, function_name: str) -> None:
        self.function_changed.emit(function_name)

    def _refresh_proxy_card(self) -> None:
        enabled = self.use_proxy_checkbox.isChecked()
        self.proxy_status_card.set_value("已启用" if enabled else "未启用")
        self.proxy_status_card.setProperty("accent", "success" if enabled else "danger")
        self.proxy_status_card.style().unpolish(self.proxy_status_card)
        self.proxy_status_card.style().polish(self.proxy_status_card)

    def _refresh_summary_cards(self) -> None:
        total_count = self.account_table.rowCount()
        logged_in_count = 0
        pending_count = 0
        for row in range(total_count):
            login_item = self.account_table.item(row, self.account_table.LOGIN_STATUS_COLUMN)
            action_item = self.account_table.item(row, self.account_table.ACTION_STATUS_COLUMN)
            if login_item and "已登录" in login_item.text():
                logged_in_count += 1
            if action_item and any(word in action_item.text() for word in ["待处理", "等待", "重试", "登录中"]):
                pending_count += 1
        self.total_accounts_card.set_value(str(total_count))
        self.logged_in_accounts_card.set_value(str(logged_in_count))
        self.pending_accounts_card.set_value(str(pending_count))

    def mark_row_running(self, row: int) -> None:
        self.account_table.update_row_status(row, login_status="登录中", action_status="协议执行中")

    def apply_login_result(self, row: int, token: str, login_status: str, action_status: str) -> None:
        self.account_table.update_row_status(row, token=token, login_status=login_status, action_status=action_status)

    def set_running_state(self, running: bool) -> None:
        self.start_button.setEnabled(not running)
        self.stop_button.setEnabled(running)
        self.start_button.setText("执行中..." if running else "开始操作")
        self.start_button.setDown(running)
