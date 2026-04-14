from __future__ import annotations

import asyncio
from collections import deque
from datetime import datetime
from typing import Any

from PySide6.QtCore import QTimer, Slot
from PySide6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QMainWindow,
    QProgressBar,
    QStackedWidget,
    QStatusBar,
    QTabBar,
    QVBoxLayout,
    QWidget,
)

from services.login_manager import AccountTask, LoginManager
from services.login_record_service import LoginRecordService
from services.proxy_service import ProxyFetchResult, ProxyService
from ui.pages.home_page import HomePage
from ui.pages.log_page import LogPage
from ui.pages.proxy_page import ProxyPage


class MainWindow(QMainWindow):
    def __init__(self) -> None:
        super().__init__()
        self.setWindowTitle("批量任务工具")
        self.resize(1440, 900)
        self.setMinimumSize(1200, 760)

        self.login_manager = LoginManager(self.append_log)
        self.proxy_service = ProxyService()
        self.login_record_service = LoginRecordService()

        self._current_task: asyncio.Task | None = None
        self._proxy_test_task: asyncio.Task | None = None
        self._record_write_task: asyncio.Task | None = None
        self._last_schedule_signature = ""
        self._pending_ui_results: deque[tuple[int, Any, str]] = deque()
        self._pending_record_writes: dict[str, dict[str, str]] = {}

        self._build_ui()
        self._create_status_bar()
        self._connect_signals()
        self._start_clock()
        self._start_ui_flush_timer()
        self.apply_saved_login_records()

    def _build_ui(self) -> None:
        central_widget = QWidget(self)
        central_layout = QVBoxLayout(central_widget)
        central_layout.setContentsMargins(12, 12, 12, 8)
        central_layout.setSpacing(10)

        self.nav_container = QWidget(self)
        nav_layout = QHBoxLayout(self.nav_container)
        nav_layout.setContentsMargins(0, 0, 0, 0)
        nav_layout.setSpacing(0)

        self.main_tab_bar = QTabBar(self.nav_container)
        self.main_tab_bar.setObjectName("mainTabBar")
        self.main_tab_bar.setDocumentMode(True)
        self.main_tab_bar.setExpanding(False)
        self.main_tab_bar.setMovable(False)
        self.main_tab_bar.addTab("首页")
        self.main_tab_bar.addTab("代理")
        self.main_tab_bar.addTab("日志")
        nav_layout.addStretch(1)
        nav_layout.addWidget(self.main_tab_bar)
        nav_layout.addStretch(1)

        self.home_page = HomePage(self)
        self.proxy_page = ProxyPage(self)
        self.log_page = LogPage(self)

        self.page_stack = QStackedWidget(self)
        self.page_stack.setObjectName("pageStack")
        self.page_stack.addWidget(self.home_page)
        self.page_stack.addWidget(self.proxy_page)
        self.page_stack.addWidget(self.log_page)

        central_layout.addWidget(self.nav_container)
        central_layout.addWidget(self.page_stack, 1)
        self.setCentralWidget(central_widget)

    def _create_status_bar(self) -> None:
        self.main_status_bar = QStatusBar(self)
        self.main_status_bar.setSizeGripEnabled(False)

        self.version_label = QLabel("版本: v1.0.0", self)
        self.clock_label = QLabel("", self)
        self.notice_label = QLabel("系统公告: 登录功能已接入，可以直接开始执行", self)
        self.progress_bar = QProgressBar(self)
        self.progress_bar.setRange(0, 100)
        self.progress_bar.setValue(0)
        self.progress_bar.setFixedWidth(260)

        self.main_status_bar.addWidget(self.version_label)
        self.main_status_bar.addPermanentWidget(self.progress_bar)
        self.main_status_bar.addPermanentWidget(self.clock_label)
        self.main_status_bar.addPermanentWidget(self.notice_label, 1)
        self.setStatusBar(self.main_status_bar)

    def _connect_signals(self) -> None:
        self.main_tab_bar.currentChanged.connect(self.on_tab_changed)
        self.home_page.start_requested.connect(self.on_start_requested)
        self.home_page.stop_requested.connect(self.on_stop_requested)
        self.home_page.function_changed.connect(self.on_function_changed)
        self.home_page.account_table.custom_context_action_triggered.connect(self.on_account_context_action)
        self.proxy_page.proxy_link_test_requested.connect(self.on_proxy_test_requested)

    def _start_clock(self) -> None:
        self.clock_timer = QTimer(self)
        self.clock_timer.timeout.connect(self.update_clock)
        self.clock_timer.start(1000)
        self.update_clock()

    def _start_ui_flush_timer(self) -> None:
        self.ui_flush_timer = QTimer(self)
        self.ui_flush_timer.setInterval(80)
        self.ui_flush_timer.timeout.connect(self._flush_pending_ui_work)
        self.ui_flush_timer.start()

    @Slot()
    def update_clock(self) -> None:
        now = datetime.now()
        self.clock_label.setText(now.strftime("本机时间: %Y-%m-%d %H:%M:%S"))
        self._check_auto_schedule(now)

    def _check_auto_schedule(self, now: datetime) -> None:
        if not self.home_page.schedule_enable_checkbox.isChecked():
            return
        if self._current_task and not self._current_task.done():
            return

        target = now.replace(
            hour=self.home_page.schedule_hour_spinbox.value(),
            minute=self.home_page.schedule_minute_spinbox.value(),
            second=self.home_page.schedule_second_spinbox.value(),
            microsecond=0,
        )
        if now < target:
            return

        signature = target.strftime("%Y-%m-%d %H:%M:%S")
        if signature == self._last_schedule_signature:
            return

        self._last_schedule_signature = signature
        self.append_log("INFO", "系统", f"到达定时启动时间，自动开始执行 {signature}")
        self.on_start_requested()

    @Slot(int)
    def on_tab_changed(self, index: int) -> None:
        self.page_stack.setCurrentIndex(index)
        self.main_status_bar.showMessage(f"当前页面: {self.main_tab_bar.tabText(index)}", 3000)

    @Slot()
    def on_start_requested(self) -> None:
        if self._current_task and not self._current_task.done():
            self.append_log("WARNING", "系统", "已有任务在执行，请先结束当前任务")
            return

        if self.home_page.function_select_combobox.currentText() != "登录账号":
            self.append_log("WARNING", "系统", "当前只接入了登录账号功能，领券抽奖后续再接")
            return

        checked_payloads = self.home_page.account_table.checked_row_payloads()
        payloads = checked_payloads or self.home_page.account_table.row_payloads()
        accounts = [
            AccountTask(row=int(item["row"]), phone=str(item["phone"]).strip(), password=str(item["password"]).strip())
            for item in payloads
            if str(item["phone"]).strip() and str(item["password"]).strip()
        ]
        if not accounts:
            self.append_log("WARNING", "系统", "表格中没有可执行的账号，请先右键粘贴手机号和密码")
            return

        if self.home_page.use_proxy_checkbox.isChecked():
            self.login_manager.proxy_service.clear_pool()
            self.proxy_service.clear_pool()
            self.append_log("INFO", "系统", "任务启动前已清空代理池，准备重新提取代理")

        table = self.home_page.account_table
        table.setUpdatesEnabled(False)
        try:
            for account in accounts:
                self.home_page.mark_row_running(account.row)
        finally:
            table.setUpdatesEnabled(True)
            table.viewport().update()

        self.progress_bar.setValue(0)
        self.home_page.set_running_state(True)
        self._current_task = asyncio.create_task(self._run_login(accounts))
        self._current_task.add_done_callback(lambda _: self._restore_after_task())

    async def _run_login(self, accounts: list[AccountTask]) -> None:
        self.append_log(
            "INFO",
            "系统",
            f"开始批量登录，账号数={len(accounts)} 并发={self.home_page.thread_count_spinbox.value()}",
        )
        await self.login_manager.run_password_login(
            accounts=accounts,
            concurrency=self.home_page.thread_count_spinbox.value(),
            delay_seconds=self.home_page.delay_seconds_spinbox.value(),
            draw_count=self.home_page.draw_count_spinbox.value(),
            use_proxy=self.home_page.use_proxy_checkbox.isChecked(),
            progress_callback=self.on_login_progress,
            state_callback=self.on_progress_changed,
        )
        self.append_log("INFO", "系统", "本轮登录任务已结束")

    @Slot()
    def on_stop_requested(self) -> None:
        self.login_manager.stop()
        if self._current_task and not self._current_task.done():
            self._current_task.cancel()
        self.append_log("WARNING", "系统", "已发送停止信号")
        self._restore_after_task()

    @Slot(str)
    def on_function_changed(self, function_name: str) -> None:
        self.notice_label.setText(f"系统公告: 当前功能 {function_name}")

    @Slot(str)
    def on_account_context_action(self, action_key: str) -> None:
        if action_key != "load_login_records":
            return

        if self.home_page.account_table.rowCount() == 0:
            imported = self.load_all_login_records_to_table()
            if imported == 0:
                self.main_status_bar.showMessage("本地没有可读取的登录记录", 3000)
            return

        matched = self.apply_saved_login_records(force_notice=True)
        if matched == 0:
            self.main_status_bar.showMessage("未匹配到可读取的登录记录", 3000)

    @Slot(int)
    def on_proxy_test_requested(self, requested_count: int) -> None:
        if self._proxy_test_task and not self._proxy_test_task.done():
            self.append_log("WARNING", "系统", "代理测试正在进行，请稍后")
            return

        self.proxy_page.test_proxy_button.setEnabled(False)
        self.append_log("INFO", "系统", f"开始测试代理提取，数量={requested_count}")
        self._proxy_test_task = asyncio.create_task(self._run_proxy_test(requested_count))
        self._proxy_test_task.add_done_callback(lambda _: self.proxy_page.test_proxy_button.setEnabled(True))

    async def _run_proxy_test(self, requested_count: int) -> None:
        result = await asyncio.to_thread(self.proxy_service.fetch_proxies, requested_count)
        self._apply_proxy_test_result(result)

    def _apply_proxy_test_result(self, result: ProxyFetchResult) -> None:
        self.proxy_page.apply_test_result(result)
        self.append_log("INFO" if result.success else "ERROR", "系统", result.message)

    def on_login_progress(self, row: int, result) -> None:
        password_item = self.home_page.account_table.item(row, self.home_page.account_table.PASSWORD_COLUMN)
        password = password_item.text() if password_item is not None else ""
        self._pending_ui_results.append((row, result, password))

    def on_progress_changed(self, completed: int, total: int, percent: int) -> None:
        self.progress_bar.setValue(percent)
        self.notice_label.setText(f"系统公告: 执行进度 {completed}/{total}")

    def apply_saved_login_records(self, force_notice: bool = False) -> int:
        records_map = self.login_record_service.load_all()
        matched = 0
        table = self.home_page.account_table
        table.setUpdatesEnabled(False)
        try:
            for payload in table.row_payloads():
                phone = str(payload["phone"]).strip()
                if not phone:
                    continue
                record = records_map.get(phone)
                if not record:
                    continue
                matched += 1
                table.update_row_status(
                    int(payload["row"]),
                    password=str(record.get("password", "")),
                    token=str(record.get("token", "")),
                    login_status=str(record.get("login_status", "已登录")),
                    action_status=str(record.get("action_status", "已匹配登录记录")),
                )
        finally:
            table.setUpdatesEnabled(True)
            table.viewport().update()

        if force_notice:
            self.append_log("INFO", "系统", f"已读取登录记录，匹配 {matched} 条")
        return matched

    def load_all_login_records_to_table(self) -> int:
        records = self.login_record_service.all_records()
        if not records:
            self.append_log("WARNING", "系统", "本地没有可读取的登录记录")
            return 0

        rows: list[list[str]] = []
        for record in records:
            rows.append(
                [
                    str(record.get("phone", "")),
                    str(record.get("password", "")),
                    str(record.get("token", "")),
                    str(record.get("login_status", "已登录")),
                    str(record.get("action_status", "已匹配登录记录")),
                ]
            )
        self.home_page.account_table.load_rows(rows)
        self.append_log("INFO", "系统", f"已从本地登录记录导入 {len(rows)} 条账号")
        return len(rows)

    def _flush_pending_ui_work(self) -> None:
        if not self._pending_ui_results and not self._pending_record_writes:
            return

        table = self.home_page.account_table
        if self._pending_ui_results:
            table.setUpdatesEnabled(False)
            try:
                while self._pending_ui_results:
                    row, result, password = self._pending_ui_results.popleft()
                    self.home_page.apply_login_result(
                        row=row,
                        token=result.token,
                        login_status=result.login_status,
                        action_status=result.action_status,
                    )
                    if result.success and result.token:
                        self._pending_record_writes[result.phone] = {
                            "phone": result.phone,
                            "password": password,
                            "token": result.token,
                            "login_status": result.login_status,
                            "action_status": result.action_status,
                        }
            finally:
                table.setUpdatesEnabled(True)
                table.viewport().update()

        if self._pending_record_writes and (self._record_write_task is None or self._record_write_task.done()):
            batch = list(self._pending_record_writes.values())
            self._pending_record_writes.clear()
            self._record_write_task = asyncio.create_task(asyncio.to_thread(self.login_record_service.save_records, batch))

    def _restore_after_task(self) -> None:
        self._flush_pending_ui_work()
        self.home_page.set_running_state(False)
        if 0 < self.progress_bar.value() < 100:
            self.progress_bar.setValue(100)

    def append_log(self, level: str, account: str, message: str) -> None:
        self.log_page.enqueue_runtime_log(level, account, message)
        self.notice_label.setText(f"系统公告: {message}")
