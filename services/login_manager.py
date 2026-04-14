from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from typing import Callable

import requests

from services.protocol_service import LoginResult, ProtocolService
from services.proxy_service import ProxyService


@dataclass(slots=True)
class AccountTask:
    row: int
    phone: str
    password: str


class LoginManager:
    MAX_RETRIES = 5

    def __init__(self, logger: Callable[[str, str, str], None]) -> None:
        self.logger = logger
        self.proxy_service = ProxyService()
        self._stop_requested = False

    @staticmethod
    def _is_empty_response_result(result: LoginResult) -> bool:
        return not bool(result.raw)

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

                result = await self._login_with_retries(account, draw_count, use_proxy)
                progress_callback(account.row, result)
                self.logger("SUCCESS" if result.success else "ERROR", account.phone, result.message)
                completed += 1
                if state_callback is not None:
                    percent = int(completed * 100 / total) if total else 0
                    state_callback(completed, total, percent)
                if delay_seconds > 0 and not self._stop_requested:
                    await asyncio.sleep(delay_seconds)

        await asyncio.gather(*(worker(account) for account in accounts), return_exceptions=True)

    async def _login_with_retries(self, account: AccountTask, draw_count: int, use_proxy: bool) -> LoginResult:
        last_result: LoginResult | None = None
        last_error = "请求失败"

        for attempt in range(1, self.MAX_RETRIES + 1):
            if self._stop_requested:
                break

            proxy = self.proxy_service.allocate_proxy() if use_proxy else None
            self.logger(
                "INFO",
                account.phone,
                f"开始执行登录，第 {attempt}/{self.MAX_RETRIES} 次，抽奖次数={draw_count}，代理={proxy or '直连'}",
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
                if result.success:
                    return result

                last_result = result
                last_error = result.message
                should_retry = self._is_empty_response_result(result)
                if not should_retry:
                    return result
                if attempt < self.MAX_RETRIES:
                    self.logger(
                        "WARNING",
                        account.phone,
                        f"第 {attempt} 次请求返回为空，准备重试{('并重新分配代理' if use_proxy else '')}",
                    )
            except (requests.Timeout, requests.ConnectionError) as exc:
                last_error = f"网络异常或超时: {exc}"
                if attempt < self.MAX_RETRIES:
                    self.logger(
                        "WARNING",
                        account.phone,
                        f"第 {attempt} 次请求超时，5 秒未完成，准备重试并重新分配代理",
                    )
            except Exception as exc:
                last_error = str(exc)
                if attempt < self.MAX_RETRIES:
                    self.logger(
                        "WARNING",
                        account.phone,
                        f"第 {attempt} 次请求异常，准备重试，原因: {exc}",
                    )

        if last_result is not None:
            return LoginResult(
                phone=last_result.phone,
                success=False,
                token=last_result.token,
                login_status=last_result.login_status,
                action_status=f"{last_result.action_status}，已重试 {self.MAX_RETRIES} 次",
                message=f"{last_result.message}，已重试 {self.MAX_RETRIES} 次",
                raw=last_result.raw,
            )

        return LoginResult(
            phone=account.phone,
            success=False,
            token="",
            login_status="登录异常",
            action_status=f"{last_error}，已重试 {self.MAX_RETRIES} 次",
            message=f"{last_error}，已重试 {self.MAX_RETRIES} 次",
            raw={},
        )
