from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from pathlib import Path
from typing import Any

from .models import CommentDecision, DirectMessageDecision, Post
from .provider import ChatCompletionsProvider, ContentProvider, DemoProvider
from .safety import (
    classify_direct_message_risk,
    classify_risk,
    review_content,
    review_direct_message,
    review_reply,
)
from .storage import Store


TOPICS = {
    "实用经验": ["看房检查清单", "合租前需要确认的问题", "通勤和租金如何取舍"],
    "生活观察": ["公共空间的使用习惯", "搬家后的收纳顺序", "工作日通勤体感"],
    "社区互动": ["能接受多长通勤", "找室友最看重什么", "公共用品如何分摊"],
}


class Workflow:
    def __init__(self, root: Path, provider: ContentProvider | None = None):
        self.store = Store(root)
        self.demo_provider = DemoProvider()
        self.provider = provider or ChatCompletionsProvider.from_env() or self.demo_provider

    def generate_daily_posts(self, run_date: date) -> list[dict[str, Any]]:
        posts = self.store.load_posts()
        if any(item["date"] == run_date.isoformat() for item in posts):
            raise ValueError(f"{run_date.isoformat()} 已生成过内容；为避免重复，本次不再生成")
        cutoff = run_date - timedelta(days=7)
        recent = [p for p in posts if cutoff.isoformat() <= p["date"] < run_date.isoformat()]
        recent_topics = [p["topic"] for p in recent]
        recent_contents = [p["content"] for p in recent]
        generated: list[dict[str, Any]] = []

        for index, (category, choices) in enumerate(TOPICS.items(), start=1):
            available = [topic for topic in choices if topic not in recent_topics]
            topic = (available or choices)[run_date.toordinal() % len(available or choices)]
            try:
                content = self.provider.create_post(category, topic, recent_topics)
                provider_name = type(self.provider).__name__
            except Exception as exc:
                self.store.audit("provider_fallback", operation="create_post", error=type(exc).__name__)
                content = self.demo_provider.create_post(category, topic, recent_topics)
                provider_name = type(self.demo_provider).__name__

            review = review_content(
                content,
                recent_contents + [p["content"] for p in generated],
                require_interaction=category == "社区互动",
            )
            post = Post(
                post_id=f"post-{run_date.strftime('%Y%m%d')}-{index}",
                date=run_date.isoformat(),
                category=category,
                topic=topic,
                content=content,
                title=self._title_for(category, topic),
                status="pending_review" if review.passed else "blocked",
                review=review.to_dict(),
            ).to_dict()
            generated.append(post)
            self.store.audit("post_generated", post_id=post["post_id"], status=post["status"], provider=provider_name)

        posts.extend(generated)
        self.store.save_posts(posts)
        return generated

    def process_comments(self, comments: list[dict[str, Any]]) -> list[dict[str, Any]]:
        posts = {post["post_id"]: post for post in self.store.load_posts()}
        existing = self.store.load_replies()
        seen = {reply["comment_id"] for reply in existing}
        decisions: list[dict[str, Any]] = []

        for comment in comments:
            self._validate_comment(comment)
            if comment["comment_id"] in seen:
                continue
            if comment.get("is_self"):
                self.store.audit("comment_skipped", comment_id=comment["comment_id"], reason="self_message")
                continue
            if comment.get("has_bot_reply"):
                self.store.audit(
                    "comment_skipped",
                    comment_id=comment["comment_id"],
                    reason="thread_already_replied",
                )
                continue
            post = posts.get(comment["post_id"])
            risks = classify_risk(comment["text"])
            if not post:
                decision = CommentDecision(comment["comment_id"], comment["post_id"], "human_review", ["missing_context"], None, "needs_human")
            elif risks:
                decision = CommentDecision(comment["comment_id"], comment["post_id"], "human_review", risks, None, "needs_human")
            else:
                try:
                    reply = self.provider.create_reply(post["content"], comment["text"])
                except Exception as exc:
                    self.store.audit("provider_fallback", operation="create_reply", error=type(exc).__name__)
                    reply = self.demo_provider.create_reply(post["content"], comment["text"])
                checked = review_reply(reply)
                decision = CommentDecision(
                    comment["comment_id"], comment["post_id"],
                    "auto_reply" if checked.passed else "human_review", checked.reasons,
                    reply if checked.passed else None,
                    "pending_publish" if checked.passed else "needs_human",
                )
            item = decision.to_dict()
            item.update({
                "source_text": comment["text"],
                "author_id": comment.get("author_id"),
                "author_name": comment.get("author_name"),
                "parent_id": comment.get("parent_id"),
                "thread_context": comment.get("thread_context", []),
                "source": comment.get("source", "live"),
            })
            decisions.append(item)
            self.store.audit("comment_processed", comment_id=comment["comment_id"], decision=item["decision"], risk_labels=item["risk_labels"])

        existing.extend(decisions)
        self.store.save_replies(existing)
        return decisions

    def process_direct_messages(self, messages: list[dict[str, Any]]) -> list[dict[str, Any]]:
        existing = self.store.load_direct_messages()
        seen = {item["message_id"] for item in existing}
        decisions: list[dict[str, Any]] = []

        for message in messages:
            self._validate_direct_message(message)
            if message["message_id"] in seen:
                continue
            if message.get("is_self"):
                self.store.audit("dm_skipped", message_id=message["message_id"], reason="self_message")
                continue

            risks = classify_direct_message_risk(message["text"])
            if risks:
                decision = DirectMessageDecision(
                    message["message_id"], message["conversation_id"],
                    "human_review", risks, None, "needs_human",
                )
            else:
                history = message.get("history", [])
                try:
                    generated = self.provider.create_dm_reply(history, message["text"])
                except Exception as exc:
                    self.store.audit("provider_fallback", operation="create_dm_reply", error=type(exc).__name__)
                    generated = self.demo_provider.create_dm_reply(history, message["text"])

                if generated.get("needs_human") is True:
                    reason = str(generated.get("reason") or "provider_escalation")
                    decision = DirectMessageDecision(
                        message["message_id"], message["conversation_id"],
                        "human_review", [reason], None, "needs_human",
                    )
                else:
                    reply = generated.get("reply")
                    checked = review_direct_message(reply if isinstance(reply, str) else "")
                    decision = DirectMessageDecision(
                        message["message_id"], message["conversation_id"],
                        "auto_reply" if checked.passed else "human_review",
                        checked.reasons,
                        reply.strip() if checked.passed and isinstance(reply, str) else None,
                        "pending_publish" if checked.passed else "needs_human",
                    )

            item = decision.to_dict()
            item.update({
                "source_text": message["text"],
                "sender_id": message.get("sender_id"),
                "sender_name": message.get("sender_name"),
                "history": message.get("history", []),
                "source": message.get("source", "live"),
            })
            decisions.append(item)
            seen.add(message["message_id"])
            self.store.audit(
                "dm_processed", message_id=message["message_id"],
                conversation_id=message["conversation_id"], decision=item["decision"],
                risk_labels=item["risk_labels"],
            )

        existing.extend(decisions)
        self.store.save_direct_messages(existing)
        return decisions

    def update_post(self, post_id: str, action: str, url: str | None = None) -> dict[str, Any]:
        posts = self.store.load_posts()
        post = next((item for item in posts if item["post_id"] == post_id), None)
        if not post:
            raise ValueError(f"找不到帖子 {post_id}")
        if action == "approve":
            if not post["review"]["passed"]:
                raise ValueError("规则审核未通过，不能批准")
            post["status"] = "approved"
        elif action == "published":
            if post["status"] != "approved":
                raise ValueError("帖子须先人工批准")
            if not url or not url.startswith(("http://", "https://")):
                raise ValueError("必须提供有效发布链接")
            post["status"] = "published"
            post["published_url"] = url
        self.store.save_posts(posts)
        self.store.audit(f"post_{action}", post_id=post_id, url=url)
        return post

    def mark_reply_published(
        self,
        comment_id: str,
        platform_reply_id: str | None = None,
        verified: bool = False,
    ) -> dict[str, Any]:
        replies = self.store.load_replies()
        reply = next((item for item in replies if item["comment_id"] == comment_id), None)
        if not reply:
            raise ValueError(f"找不到评论 {comment_id} 的回复")
        if reply["status"] != "pending_publish":
            raise ValueError("只有待发布回复可以登记为已发布")
        reply["status"] = "published"
        reply["published_at"] = datetime.now(timezone.utc).isoformat()
        reply["platform_reply_id"] = platform_reply_id
        reply["publish_verified"] = verified
        self.store.save_replies(replies)
        self.store.audit(
            "reply_published", comment_id=comment_id, post_id=reply["post_id"],
            reply=reply.get("reply"), platform_reply_id=platform_reply_id, verified=verified,
        )
        return reply

    def mark_direct_message_published(
        self,
        message_id: str,
        platform_reply_id: str | None = None,
        verified: bool = False,
    ) -> dict[str, Any]:
        messages = self.store.load_direct_messages()
        message = next((item for item in messages if item["message_id"] == message_id), None)
        if not message:
            raise ValueError(f"找不到私信 {message_id} 的回复")
        if message["status"] != "pending_publish":
            raise ValueError("只有待发布私信回复可以登记为已发布")
        message["status"] = "published"
        message["published_at"] = datetime.now(timezone.utc).isoformat()
        message["platform_reply_id"] = platform_reply_id
        message["publish_verified"] = verified
        self.store.save_direct_messages(messages)
        self.store.audit(
            "dm_reply_published", message_id=message_id,
            conversation_id=message["conversation_id"], reply=message.get("reply"),
            platform_reply_id=platform_reply_id, verified=verified,
        )
        return message

    @staticmethod
    def _validate_comment(comment: dict[str, Any]) -> None:
        required = {"comment_id", "post_id", "text"}
        if not required.issubset(comment) or not all(isinstance(comment[key], str) for key in required):
            raise ValueError("评论必须包含字符串 comment_id、post_id 和 text")

    @staticmethod
    def _validate_direct_message(message: dict[str, Any]) -> None:
        required = {"message_id", "conversation_id", "text"}
        if not required.issubset(message) or not all(isinstance(message[key], str) for key in required):
            raise ValueError("私信必须包含字符串 message_id、conversation_id 和 text")
        history = message.get("history", [])
        if not isinstance(history, list) or not all(
            isinstance(item, dict)
            and item.get("role") in {"user", "assistant"}
            and isinstance(item.get("content"), str)
            for item in history
        ):
            raise ValueError("私信 history 必须是包含 role 和 content 的数组")

    @staticmethod
    def _title_for(category: str, topic: str) -> str:
        if category == "实用经验":
            return topic.replace("检查清单", "，我只记三行")
        if category == "生活观察":
            return topic
        return topic + "？"
