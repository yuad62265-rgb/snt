from __future__ import annotations

from dataclasses import dataclass
from itertools import cycle
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse, urlunparse

import requests

from services.settings_service import SettingsService


@dataclass(slots=True)
class ProxyFetchResult:
    success: bool
    message: str
    proxies: list[str]


class ProxyService:
    def __init__(self) -> None:
        self.settings = SettingsService()
        self._pool: list[str] = []
        self._allocator = cycle([])

    def get_extract_link(self) -> str:
        return self.settings.value("proxy/extract_link", "", str).strip()

    def clear_pool(self) -> None:
        self._pool = []
        self._allocator = cycle([])

    def fetch_proxies(self, requested_count: int) -> ProxyFetchResult:
        extract_link = self.get_extract_link()
        if not extract_link:
            return ProxyFetchResult(False, "未配置代理提取链接", [])
        target_url = self._set_num_parameter(extract_link, max(1, requested_count))
        try:
            response = requests.get(target_url, timeout=5)
            response.raise_for_status()
            proxies = self._parse_proxy_response(response)
            if not proxies:
                return ProxyFetchResult(False, "提取成功但未解析到代理", [])
            self._pool = proxies
            self._allocator = cycle(self._pool)
            return ProxyFetchResult(True, f"成功提取代理 {len(proxies)} 个", proxies)
        except Exception as exc:
            return ProxyFetchResult(False, f"代理提取失败: {exc}", [])

    def allocate_proxy(self) -> str | None:
        if not self._pool:
            fetched = self.fetch_proxies(1)
            if not fetched.success:
                return None
        return next(self._allocator, None)

    def pool_size(self) -> int:
        return len(self._pool)

    def _set_num_parameter(self, url: str, num: int) -> str:
        parsed = urlparse(url)
        query = parse_qs(parsed.query)
        query["num"] = [str(num)]
        return urlunparse(parsed._replace(query=urlencode(query, doseq=True)))

    def _parse_proxy_response(self, response: requests.Response) -> list[str]:
        text = response.text.strip()
        if not text:
            return []
        if response.headers.get("Content-Type", "").lower().find("json") >= 0 or text.startswith("{") or text.startswith("["):
            return self._extract_from_json(response.json())
        return [self._normalize_proxy(line) for line in text.splitlines() if line.strip()]

    def _extract_from_json(self, data: Any) -> list[str]:
        proxies: list[str] = []
        if isinstance(data, list):
            for item in data:
                proxies.extend(self._extract_from_json(item))
        elif isinstance(data, dict):
            for key in ("data", "list", "rows", "proxies", "result"):
                if key in data:
                    proxies.extend(self._extract_from_json(data[key]))
            if "ip" in data and "port" in data:
                proxies.append(f"{data['ip']}:{data['port']}")
            elif "proxy" in data:
                proxies.append(self._normalize_proxy(str(data["proxy"])))
        elif isinstance(data, str):
            proxies.append(self._normalize_proxy(data))
        return [item for item in proxies if item]

    def _normalize_proxy(self, proxy: str) -> str:
        return proxy.strip()
