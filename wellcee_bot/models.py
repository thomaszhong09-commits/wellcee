from __future__ import annotations

from dataclasses import asdict, dataclass, field
from typing import Any


@dataclass
class Review:
    passed: bool
    reasons: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class Post:
    post_id: str
    date: str
    category: str
    topic: str
    content: str
    title: str = ""
    status: str = "pending_review"
    review: dict[str, Any] = field(default_factory=dict)
    published_url: str | None = None
    platform_post_id: str | None = None
    published_at: str | None = None
    publish_verified: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class CommentDecision:
    comment_id: str
    post_id: str
    decision: str
    risk_labels: list[str]
    reply: str | None
    status: str
    source_text: str = ""
    author_id: str | None = None
    author_name: str | None = None
    parent_id: str | None = None
    thread_context: list[dict[str, str]] = field(default_factory=list)
    source: str = "live"
    platform_reply_id: str | None = None
    published_at: str | None = None
    publish_verified: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)


@dataclass
class DirectMessageDecision:
    message_id: str
    conversation_id: str
    decision: str
    risk_labels: list[str]
    reply: str | None
    status: str
    source_text: str = ""
    sender_id: str | None = None
    sender_name: str | None = None
    history: list[dict[str, str]] = field(default_factory=list)
    source: str = "live"
    platform_reply_id: str | None = None
    published_at: str | None = None
    publish_verified: bool = False

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)
