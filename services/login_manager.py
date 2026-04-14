from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from typing import Callable

from services.protocol_service import LoginResult, ProtocolService
from services.proxy_service import ProxyService


@dataclass(slots=True)
class AccountTask:
    row: int
    phone: str
    password: str


class LoginManager:
    def __init__(self, logger: Callable[[str, str, str], None]) -> None:
        self.logger = logger
        self.proxy_service = ProxyService()
        self._stop_requested = False

    def stop(self) -> None:
        self._stop_requested = True

    async def run_password_login(
        self,
        accounts: list[AccountTask],
        concurrency: int,
        delay_seconds: int,
        draw_count: int,
        use_proxy: bool,
        progress_callback: Callable[[int, LoginResult], None],
        state_callback: Callable[[int, int, int], None] | None = None,
    ) -> None:
        self._stop_requested = False
        semaphore = asyncio.Semaphore(max(1, concurrency))
        total = len(accounts)
        completed = 0

        if use_proxy:
            fetch_count = max(1, min(total, max(1, concurrency), 200))
            fetch_result = await asyncio.to_thread(self.proxy_service.fetch_proxies, fetch_count)
            self.logger("INFO" if fetch_result.success else "WARNING", "系统", fetch_result.message)

        async def worker(account: AccountTask) -> None:
            nonlocal completed
            if self._stop_requested:
                return

            async with semaphore:
                if self._stop_requested:
                    return

                proxy = self.proxy_service.allocate_proxy() if use_proxy else None
                self.logger(
                    "INFO",
                    account.phone,
                    f"开始执行登录，抽奖次数={draw_count}，代理={proxy or '直连'}",
                )
                service = ProtocolService(
                    proxy=proxy,
                    request_logger=lambda name, payload, phone=account.phone, current_proxy=proxy: self.logger(
                        "INFO",
                        f"{phone}][{current_proxy or '直连'}][{name}",
                        json.dumps(payload, ensure_ascii=False),
                    ),
                )

                try:
                    result = await asyncio.to_thread(service.password_login, account.phone, account.password)
                except Exception as exc:
                    result = LoginResult(
                        phone=account.phone,
                        success=False,
                        token="",
                        login_status="登录异常",
                        action_status=str(exc),
                        message=str(exc),
                        raw={},
                    )

                progress_callback(account.row, result)
                self.logger("SUCCESS" if result.success else "ERROR", account.phone, result.message)
                completed += 1
                if state_callback is not None:
                    percent = int(completed * 100 / total) if total else 0
                    state_callback(completed, total, percent)
                if delay_seconds > 0 and not self._stop_requested:
                    await asyncio.sleep(delay_seconds)

        await asyncio.gather(*(worker(account) for account in accounts), return_exceptions=True)
