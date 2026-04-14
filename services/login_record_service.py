from __future__ import annotations

import json
from pathlib import Path
from typing import Any


class LoginRecordService:
    def __init__(self) -> None:
        self.file_path = Path(__file__).resolve().parent.parent / "login_records.json"

    def load_all(self) -> dict[str, dict[str, Any]]:
        if not self.file_path.exists():
            return {}
        try:
            return json.loads(self.file_path.read_text(encoding="utf-8"))
        except Exception:
            return {}

    def save_record(self, phone: str, password: str, token: str, login_status: str, action_status: str) -> None:
        records = self.load_all()
        records[phone] = {
            "phone": phone,
            "password": password,
            "token": token,
            "login_status": login_status,
            "action_status": action_status,
        }
        self.file_path.write_text(json.dumps(records, ensure_ascii=False, indent=2), encoding="utf-8")

    def get(self, phone: str) -> dict[str, Any] | None:
        return self.load_all().get(phone)

    def all_records(self) -> list[dict[str, Any]]:
        return list(self.load_all().values())
