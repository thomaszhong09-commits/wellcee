from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import date, datetime
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo

from .platform import PlatformAdapter, build_adapter
from .settings import RuntimeSettings
from .storage import Store
from .workflow import Workflow


@dataclass
class RunReport:
    generated: list[str] = field(default_factory=list)
    comments_processed: list[str] = field(default_factory=list)
    posts_published: list[str] = field(default_factory=list)
    replies_published: list[str] = field(default_factory=list)
    direct_messages_processed: list[str] = field(default_factory=list)
    direct_messages_published: list[str] = field(default_factory=list)
    needs_human: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return self.__dict__.copy()


class StandaloneRuntime:
    def __init__(
        self,
        root: Path,
        settings: RuntimeSettings | None = None,
        adapter: PlatformAdapter | None = None,
        workflow: Workflow | None = None,
    ):
        self.root = root
        self.settings = settings or RuntimeSettings.load(root)
        self.store = Store(root)
        self.workflow = workflow or Workflow(root)
        self.adapter = adapter or build_adapter(root, self.settings)
        self.zone = ZoneInfo(self.settings.timezone)

    def run_once(self, now: datetime | None = None) -> RunReport:
        current = now.astimezone(self.zone) if now else datetime.now(self.zone)
        report = RunReport()
        posts = self.store.load_posts()

        if not any(item.get("date") == current.date().isoformat() for item in posts):
            try:
                created = self.workflow.generate_daily_posts(current.date())
                report.generated.extend(item["post_id"] for item in created)
                posts = self.store.load_posts()
            except Exception as exc:
                self._error(report, "generate_daily_posts", exc)

        if self.settings.auto_approve_posts:
            for post in posts:
                if post.get("date") == current.date().isoformat() and post.get("status") == "pending_review":
                    try:
                        self.workflow.update_post(post["post_id"], "approve")
                    except Exception as exc:
                        self._error(report, f"approve:{post['post_id']}", exc)
            posts = self.store.load_posts()

        due_posts = self._due_posts(current, posts)
        if due_posts:
            if self.settings.auto_publish_posts:
                self._publish_due_posts(current, report)

            published = [
                post for post in self.store.load_posts()
                if post.get("status") == "published"
            ]
            self._process_engagement(published, report)

            if self.settings.auto_publish_replies:
                self._publish_replies(report)
            if self.settings.auto_publish_direct_messages:
                self._publish_direct_messages(report)

        self.store.audit(
            "runtime_cycle",
            now=current.isoformat(),
            post_batch=bool(due_posts),
            report=report.to_dict(),
        )
        return report

    def _process_engagement(self, published: list[dict[str, Any]], report: RunReport) -> None:
        try:
            comments = self.adapter.fetch_comments(published)
            decisions = self.workflow.process_comments(comments)
            report.comments_processed.extend(item["comment_id"] for item in decisions)
            report.needs_human.extend(
                item["comment_id"] for item in decisions if item.get("status") == "needs_human"
            )
        except Exception as exc:
            self._error(report, "fetch_or_process_comments", exc)

        if self.settings.direct_messages_enabled:
            try:
                messages = self.adapter.fetch_direct_messages()
                decisions = self.workflow.process_direct_messages(messages)
                report.direct_messages_processed.extend(item["message_id"] for item in decisions)
                report.needs_human.extend(
                    item["message_id"] for item in decisions if item.get("status") == "needs_human"
                )
            except Exception as exc:
                self._error(report, "fetch_or_process_direct_messages", exc)

    def serve_forever(self) -> None:
        self.store.audit("runtime_started", adapter=self.settings.adapter)
        while True:
            try:
                self.run_once()
            except Exception as exc:
                self.store.audit("runtime_uncaught_error", error=f"{type(exc).__name__}: {exc}")
            time.sleep(max(30, self.settings.poll_interval_seconds))

    def doctor(self) -> dict[str, Any]:
        result = {
            "adapter": self.settings.adapter,
            "timezone": self.settings.timezone,
            "data_writable": self.root.joinpath("data").exists(),
            "llm_configured": bool(__import__("os").getenv("LLM_API_KEY")),
            "auto_approve_posts": self.settings.auto_approve_posts,
            "auto_publish_posts": self.settings.auto_publish_posts,
            "auto_publish_replies": self.settings.auto_publish_replies,
            "direct_messages_enabled": self.settings.direct_messages_enabled,
            "auto_publish_direct_messages": self.settings.auto_publish_direct_messages,
        }
        if self.settings.adapter == "appium_android":
            import shutil
            result["adb_available"] = shutil.which("adb") is not None
            try:
                import appium  # noqa: F401
                result["appium_client_available"] = True
            except ImportError:
                result["appium_client_available"] = False
        return result

    def _due_posts(self, now: datetime, posts: list[dict[str, Any]]) -> list[dict[str, Any]]:
        due: list[dict[str, Any]] = []
        for post in posts:
            if post.get("date") != now.date().isoformat() or post.get("status") != "approved":
                continue
            slot = self.settings.post_slots.get(post.get("category"))
            if slot and now.strftime("%H:%M") >= slot:
                due.append(post)
        return sorted(due, key=lambda post: self.settings.post_slots.get(post.get("category"), ""))

    def _publish_due_posts(self, now: datetime, report: RunReport) -> None:
        posts = self.store.load_posts()
        for post in posts:
            if post.get("date") != now.date().isoformat() or post.get("status") != "approved":
                continue
            slot = self.settings.post_slots.get(post.get("category"))
            if not slot or now.strftime("%H:%M") < slot:
                continue
            result = self.adapter.publish_post(post)
            if not result.success or not result.verified:
                self.store.audit("post_publish_failed", post_id=post["post_id"], error=result.error)
                if result.error != "manual_handoff_required":
                    report.errors.append(f"publish:{post['post_id']}:{result.error}")
                continue
            post["status"] = "published"
            post["platform_post_id"] = result.platform_id
            post["published_url"] = result.url
            post["published_at"] = datetime.now(self.zone).isoformat()
            post["publish_verified"] = True
            report.posts_published.append(post["post_id"])
            self.store.audit(
                "post_published", post_id=post["post_id"], platform_post_id=result.platform_id,
                url=result.url, verified=True,
            )
        self.store.save_posts(posts)

    def _publish_replies(self, report: RunReport) -> None:
        posts = {post["post_id"]: post for post in self.store.load_posts()}
        replies = self.store.load_replies()
        changed = False
        for reply in replies:
            if reply.get("status") != "pending_publish" or reply.get("source", "live") != "live":
                continue
            post = posts.get(reply["post_id"])
            if not post or post.get("status") != "published":
                continue
            result = self.adapter.publish_reply(post, reply)
            if not result.success or not result.verified:
                self.store.audit("reply_publish_failed", comment_id=reply["comment_id"], error=result.error)
                if result.error != "manual_handoff_required":
                    report.errors.append(f"reply:{reply['comment_id']}:{result.error}")
                continue
            reply["status"] = "published"
            reply["published_at"] = datetime.now(self.zone).isoformat()
            reply["platform_reply_id"] = result.platform_id
            reply["publish_verified"] = True
            changed = True
            report.replies_published.append(reply["comment_id"])
            self.store.audit(
                "reply_published", comment_id=reply["comment_id"], post_id=reply["post_id"],
                source_text=reply.get("source_text"), reply=reply.get("reply"),
                platform_reply_id=result.platform_id, verified=True,
            )
        if changed:
            self.store.save_replies(replies)

    def _publish_direct_messages(self, report: RunReport) -> None:
        messages = self.store.load_direct_messages()
        changed = False
        for message in messages:
            if message.get("status") != "pending_publish" or message.get("source", "live") != "live":
                continue
            result = self.adapter.publish_direct_message(message)
            if not result.success or not result.verified:
                self.store.audit("dm_publish_failed", message_id=message["message_id"], error=result.error)
                if result.error != "manual_handoff_required":
                    report.errors.append(f"dm:{message['message_id']}:{result.error}")
                continue
            message["status"] = "published"
            message["published_at"] = datetime.now(self.zone).isoformat()
            message["platform_reply_id"] = result.platform_id
            message["publish_verified"] = True
            changed = True
            report.direct_messages_published.append(message["message_id"])
            self.store.audit(
                "dm_reply_published", message_id=message["message_id"],
                conversation_id=message["conversation_id"], source_text=message.get("source_text"),
                reply=message.get("reply"), platform_reply_id=result.platform_id, verified=True,
            )
        if changed:
            self.store.save_direct_messages(messages)

    def _error(self, report: RunReport, operation: str, exc: Exception) -> None:
        message = f"{operation}:{type(exc).__name__}:{exc}"
        report.errors.append(message)
        self.store.audit("runtime_error", operation=operation, error=f"{type(exc).__name__}: {exc}")
