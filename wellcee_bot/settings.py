from __future__ import annotations

import json
import os
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any


@dataclass
class RuntimeSettings:
    adapter: str = "manual"
    timezone: str = "Asia/Shanghai"
    post_slots: dict[str, str] = field(default_factory=lambda: {
        "实用经验": "09:00",
        "生活观察": "14:00",
        "社区互动": "20:00",
    })
    poll_interval_seconds: int = 300
    auto_approve_posts: bool = False
    auto_publish_posts: bool = False
    auto_publish_replies: bool = False
    direct_messages_enabled: bool = True
    auto_publish_direct_messages: bool = False
    appium_server: str = "http://127.0.0.1:4723"
    android_device: str = "emulator-5554"
    android_package: str = "find.home"
    android_activity: str = "com.renting.activity.MainActivity"
    bot_author_id: str = ""

    @classmethod
    def load(cls, root: Path) -> "RuntimeSettings":
        path = root / "config" / "runtime.json"
        raw: dict[str, Any] = {}
        if path.exists():
            loaded = json.loads(path.read_text(encoding="utf-8"))
            if not isinstance(loaded, dict):
                raise ValueError("config/runtime.json 顶层必须是对象")
            raw = loaded
        allowed = set(cls.__dataclass_fields__)
        values = {key: value for key, value in raw.items() if key in allowed}
        settings = cls(**values)
        settings.adapter = os.getenv("WELLCEE_ADAPTER", settings.adapter)
        return settings
