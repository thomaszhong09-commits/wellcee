from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


class Store:
    def __init__(self, root: Path):
        self.root = root
        self.data_dir = root / "data"
        self.posts_file = self.data_dir / "posts.json"
        self.replies_file = self.data_dir / "replies.json"
        self.direct_messages_file = self.data_dir / "direct_messages.json"
        self.audit_file = self.data_dir / "audit.jsonl"

    def init(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        if not self.posts_file.exists():
            self._write(self.posts_file, [])
        if not self.replies_file.exists():
            self._write(self.replies_file, [])
        if not self.direct_messages_file.exists():
            self._write(self.direct_messages_file, [])
        self.audit_file.touch(exist_ok=True)

    def load_posts(self) -> list[dict[str, Any]]:
        self.init()
        return self._read(self.posts_file)

    def save_posts(self, posts: list[dict[str, Any]]) -> None:
        self.init()
        self._write(self.posts_file, posts)

    def load_replies(self) -> list[dict[str, Any]]:
        self.init()
        return self._read(self.replies_file)

    def save_replies(self, replies: list[dict[str, Any]]) -> None:
        self.init()
        self._write(self.replies_file, replies)

    def load_direct_messages(self) -> list[dict[str, Any]]:
        self.init()
        return self._read(self.direct_messages_file)

    def save_direct_messages(self, messages: list[dict[str, Any]]) -> None:
        self.init()
        self._write(self.direct_messages_file, messages)

    def audit(self, event: str, **details: Any) -> None:
        self.init()
        record = {
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "event": event,
            **details,
        }
        with self.audit_file.open("a", encoding="utf-8") as handle:
            handle.write(json.dumps(record, ensure_ascii=False) + "\n")

    @staticmethod
    def _read(path: Path) -> Any:
        return json.loads(path.read_text(encoding="utf-8"))

    @staticmethod
    def _write(path: Path, value: Any) -> None:
        temp = path.with_suffix(path.suffix + ".tmp")
        temp.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")
        temp.replace(path)
