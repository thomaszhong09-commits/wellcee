from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Protocol


@dataclass
class PublishResult:
    success: bool
    platform_id: str | None = None
    url: str | None = None
    verified: bool = False
    error: str | None = None


class PlatformAdapter(Protocol):
    def fetch_comments(self, posts: list[dict[str, Any]]) -> list[dict[str, Any]]: ...
    def fetch_direct_messages(self) -> list[dict[str, Any]]: ...
    def publish_post(self, post: dict[str, Any]) -> PublishResult: ...
    def publish_reply(self, post: dict[str, Any], decision: dict[str, Any]) -> PublishResult: ...
    def publish_direct_message(self, decision: dict[str, Any]) -> PublishResult: ...


class ManualPlatformAdapter:
    """A deterministic adapter for demos and human handoff.

    Incoming comments are read from data/inbox/comments.json. Publish requests are
    written to data/outbox/actions.json; they are never presented as real Wellcee
    publication results.
    """

    def __init__(self, root: Path):
        self.inbox = root / "data" / "inbox" / "comments.json"
        self.dm_inbox = root / "data" / "inbox" / "direct_messages.json"
        self.outbox = root / "data" / "outbox" / "actions.json"
        self.inbox.parent.mkdir(parents=True, exist_ok=True)
        self.outbox.parent.mkdir(parents=True, exist_ok=True)
        if not self.inbox.exists():
            self.inbox.write_text("[]\n", encoding="utf-8")
        if not self.dm_inbox.exists():
            self.dm_inbox.write_text("[]\n", encoding="utf-8")
        if not self.outbox.exists():
            self.outbox.write_text("[]\n", encoding="utf-8")

    def fetch_comments(self, posts: list[dict[str, Any]]) -> list[dict[str, Any]]:
        items = json.loads(self.inbox.read_text(encoding="utf-8"))
        if not isinstance(items, list):
            raise ValueError("data/inbox/comments.json 顶层必须是数组")
        published_ids = {post["post_id"] for post in posts if post.get("status") == "published"}
        return [item for item in items if item.get("post_id") in published_ids]

    def fetch_direct_messages(self) -> list[dict[str, Any]]:
        items = json.loads(self.dm_inbox.read_text(encoding="utf-8"))
        if not isinstance(items, list):
            raise ValueError("data/inbox/direct_messages.json 顶层必须是数组")
        return items

    def publish_post(self, post: dict[str, Any]) -> PublishResult:
        return self._enqueue("post", post["post_id"], {"post": post})

    def publish_reply(self, post: dict[str, Any], decision: dict[str, Any]) -> PublishResult:
        return self._enqueue(
            "reply", decision["comment_id"], {"post": post, "decision": decision}
        )

    def publish_direct_message(self, decision: dict[str, Any]) -> PublishResult:
        return self._enqueue(
            "direct_message", decision["message_id"], {"decision": decision}
        )

    def _enqueue(self, kind: str, identity: str, payload: dict[str, Any]) -> PublishResult:
        actions = json.loads(self.outbox.read_text(encoding="utf-8"))
        key = f"{kind}:{identity}"
        if not any(action.get("idempotency_key") == key for action in actions):
            actions.append({
                "idempotency_key": key,
                "kind": kind,
                "created_at": datetime.now(timezone.utc).isoformat(),
                "status": "awaiting_platform",
                **payload,
            })
            self.outbox.write_text(json.dumps(actions, ensure_ascii=False, indent=2), encoding="utf-8")
        digest = hashlib.sha256(key.encode()).hexdigest()[:16]
        return PublishResult(False, platform_id=f"outbox-{digest}", error="manual_handoff_required")


def build_adapter(root: Path, settings: Any) -> PlatformAdapter:
    if settings.adapter == "manual":
        return ManualPlatformAdapter(root)
    if settings.adapter == "appium_android":
        from .platform_appium import AndroidAppiumAdapter
        return AndroidAppiumAdapter(root, settings)
    raise ValueError(f"未知平台适配器：{settings.adapter}")
