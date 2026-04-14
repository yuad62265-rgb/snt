from __future__ import annotations

from PySide6.QtCore import Signal
from PySide6.QtWidgets import (
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QSpinBox,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from services.proxy_service import ProxyFetchResult
from services.settings_service import SettingsService


class ProxyPage(QWidget):
    proxy_link_changed = Signal(str)
    proxy_link_test_requested = Signal(int)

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
        page_layout.setSpacing(10)

        self.page_hint_label = QLabel("配置代理提取链接。系统执行任务时会按并发数自动修改 num 参数提取代理并轮询分配。", self)
        page_layout.addWidget(self.page_hint_label)

        self.proxy_group_box = QGroupBox("代理配置", self)
        form_layout = QFormLayout(self.proxy_group_box)
        form_layout.setContentsMargins(16, 18, 16, 16)
        form_layout.setHorizontalSpacing(10)
        form_layout.setVerticalSpacing(10)

        self.proxy_link_text_edit = QTextEdit(self.proxy_group_box)
        self.proxy_link_text_edit.setAcceptRichText(False)
        self.proxy_link_text_edit.setMinimumHeight(120)
        self.proxy_test_num_spinbox = QSpinBox(self.proxy_group_box)
        self.proxy_test_num_spinbox.setRange(1, 500)
        self.proxy_test_num_spinbox.setValue(5)
        self.proxy_test_num_spinbox.setMaximumWidth(100)
        self.test_proxy_button = QPushButton("测试提取并刷新代理池", self.proxy_group_box)

        row = QHBoxLayout()
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(8)
        row.addWidget(self.proxy_test_num_spinbox)
        row.addWidget(self.test_proxy_button)
        row.addStretch(1)
        row_widget = QWidget(self.proxy_group_box)
        row_widget.setLayout(row)

        self.proxy_preview_text = QTextEdit(self.proxy_group_box)
        self.proxy_preview_text.setReadOnly(True)
        self.proxy_preview_text.setMinimumHeight(180)

        form_layout.addRow("提取链接", self.proxy_link_text_edit)
        form_layout.addRow("测试数量", row_widget)
        form_layout.addRow("当前代理池", self.proxy_preview_text)
        page_layout.addWidget(self.proxy_group_box)

    def _connect_signals(self) -> None:
        self.proxy_link_text_edit.textChanged.connect(self.on_proxy_link_changed)
        self.proxy_link_text_edit.textChanged.connect(self._save_settings)
        self.proxy_test_num_spinbox.valueChanged.connect(self._save_settings)
        self.test_proxy_button.clicked.connect(lambda: self.proxy_link_test_requested.emit(self.proxy_test_num_spinbox.value()))

    def _load_settings(self) -> None:
        self._is_loading_settings = True
        self.proxy_link_text_edit.setPlainText(self.settings_service.value("proxy/extract_link", "", str))
        self.proxy_test_num_spinbox.setValue(self.settings_service.value("proxy/test_count", 5, int))
        self._is_loading_settings = False

    def _save_settings(self) -> None:
        if self._is_loading_settings:
            return
        self.settings_service.set_value("proxy/extract_link", self.proxy_link_text_edit.toPlainText().strip())
        self.settings_service.set_value("proxy/test_count", self.proxy_test_num_spinbox.value())

    def on_proxy_link_changed(self) -> None:
        self.proxy_link_changed.emit(self.proxy_link_text_edit.toPlainText().strip())

    def apply_test_result(self, result: ProxyFetchResult) -> None:
        lines = [result.message]
        if result.proxies:
            lines.extend(result.proxies)
        self.proxy_preview_text.setPlainText("\n".join(lines))
