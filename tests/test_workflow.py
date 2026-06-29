from __future__ import annotations

import json
import tempfile
import unittest
from datetime import date, datetime
from pathlib import Path
from zoneinfo import ZoneInfo

from wellcee_bot.platform import PublishResult
from wellcee_bot.platform_appium import AndroidAppiumAdapter
from wellcee_bot.runtime import StandaloneRuntime
from wellcee_bot.safety import (
    classify_direct_message_risk,
    classify_risk,
    review_content,
    review_reply,
)
from wellcee_bot.settings import RuntimeSettings
from wellcee_bot.workflow import Workflow


class FakeAdapter:
    def __init__(self):
        self.comments = []
        self.direct_messages = []
        self.fetch_comment_calls = 0
        self.fetch_direct_message_calls = 0

    def fetch_comments(self, posts):
        self.fetch_comment_calls += 1
        return self.comments

    def fetch_direct_messages(self):
        self.fetch_direct_message_calls += 1
        return self.direct_messages

    def publish_post(self, post):
        return PublishResult(True, platform_id="p-" + post["post_id"], url="https://example.test/post", verified=True)

    def publish_reply(self, post, decision):
        return PublishResult(True, platform_id="r-" + decision["comment_id"], verified=True)

    def publish_direct_message(self, decision):
        return PublishResult(True, platform_id="dm-" + decision["message_id"], verified=True)


class WorkflowTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.workflow = Workflow(self.root)

    def tearDown(self) -> None:
        self.temp.cleanup()

    def test_generates_three_reviewable_categories(self) -> None:
        posts = self.workflow.generate_daily_posts(date(2026, 6, 19))
        self.assertEqual(3, len(posts))
        self.assertEqual({"实用经验", "生活观察", "社区互动"}, {p["category"] for p in posts})
        self.assertTrue(all(p["status"] == "pending_review" for p in posts))

    def test_same_day_is_idempotency_guarded(self) -> None:
        self.workflow.generate_daily_posts(date(2026, 6, 19))
        with self.assertRaises(ValueError):
            self.workflow.generate_daily_posts(date(2026, 6, 19))

    def test_repeated_topic_window_still_generates_reviewable_posts(self) -> None:
        for day in (19, 20, 21, 22):
            posts = self.workflow.generate_daily_posts(date(2026, 6, day))
            self.assertTrue(all(p["status"] == "pending_review" for p in posts))

    def test_high_risk_comment_goes_to_human(self) -> None:
        self.workflow.generate_daily_posts(date(2026, 6, 19))
        decisions = self.workflow.process_comments([{
            "comment_id": "c1", "post_id": "post-20260619-1", "text": "发身份证，先付定金再看房"
        }])
        self.assertEqual("human_review", decisions[0]["decision"])
        self.assertIn("payment", decisions[0]["risk_labels"])
        self.assertIn("personal_data", decisions[0]["risk_labels"])

    def test_low_risk_comment_produces_pending_reply(self) -> None:
        self.workflow.generate_daily_posts(date(2026, 6, 19))
        decisions = self.workflow.process_comments([{
            "comment_id": "c2", "post_id": "post-20260619-3", "text": "我最多接受45分钟通勤"
        }])
        self.assertEqual("auto_reply", decisions[0]["decision"])
        self.assertEqual("pending_publish", decisions[0]["status"])

        published = self.workflow.mark_reply_published("c2")
        self.assertEqual("published", published["status"])
        self.assertIn("published_at", published)

    def test_safety_and_similarity_rules(self) -> None:
        self.assertIn("offline", classify_risk("今晚线下见面看房"))
        text = "看房时可以先听一分钟楼道噪音，再观察窗户密封情况。这些小地方比照片更真实。你最在意哪一点？"
        self.assertFalse(review_content(text, [text]).passed)
        self.assertFalse(review_content("建议大家综合考虑通勤和预算，关键是大家找到适合自己的平衡。你怎么看？").passed)
        self.assertFalse(review_reply("这个角度很实在，我也觉得需要综合考虑。").passed)
        self.assertFalse(review_content("宝子们，这套房拎包入住，手慢无，评论区告诉我。").passed)
        self.assertFalse(review_content("如果是我，会先一人分一层。听起来有点像给冰箱排工位，但至少方便。房间也能清爽一些。").passed)
        self.assertTrue(review_content("窗关上后先安静站一分钟，楼道和马路的声音会比照片诚实。写进备忘录就够了。").passed)
        self.assertFalse(review_content("纸巾到底该轮流买还是平摊，我到现在也没想明白。", require_interaction=True).passed)

    def test_self_comment_is_ignored(self) -> None:
        self.workflow.generate_daily_posts(date(2026, 6, 19))
        result = self.workflow.process_comments([{
            "comment_id": "self-1", "post_id": "post-20260619-1", "text": "这是我自己的回复", "is_self": True
        }])
        self.assertEqual([], result)

    def test_comment_thread_already_replied_by_bot_is_ignored(self) -> None:
        self.workflow.generate_daily_posts(date(2026, 6, 19))
        result = self.workflow.process_comments([{
            "comment_id": "already-replied-1",
            "post_id": "post-20260619-1",
            "text": "隔音要怎么看",
            "has_bot_reply": True,
            "thread_context": [{
                "author_name": "小栖",
                "target_name": "访客甲",
                "text": "可以关窗安静听一分钟",
            }],
        }])
        self.assertEqual([], result)

    def test_direct_message_risk_idempotency_and_publish_state(self) -> None:
        low_risk = {
            "message_id": "dm-1", "conversation_id": "thread-1",
            "text": "通勤时间你会怎么选", "sender_name": "测试用户",
            "history": [{"role": "assistant", "content": "你好"}],
        }
        first = self.workflow.process_direct_messages([low_risk])
        self.assertEqual("auto_reply", first[0]["decision"])
        self.assertEqual("pending_publish", first[0]["status"])
        self.assertEqual([], self.workflow.process_direct_messages([low_risk]))
        published = self.workflow.mark_direct_message_published("dm-1", verified=True)
        self.assertEqual("published", published["status"])
        self.assertTrue(published["publish_verified"])

        high_risk = self.workflow.process_direct_messages([{
            "message_id": "dm-2", "conversation_id": "thread-1",
            "text": "加微信，今晚见面看房再付定金", "sender_name": "测试用户",
            "history": [],
        }])
        self.assertEqual("needs_human", high_risk[0]["status"])
        self.assertIn("payment", high_risk[0]["risk_labels"])
        self.assertIn("personal_data", high_risk[0]["risk_labels"])
        self.assertIn("offline", high_risk[0]["risk_labels"])
        self.assertIn("listing_context", classify_direct_message_risk("房源还在吗"))
        self.assertIn("personal_data", classify_direct_message_risk("手机号是13800138000"))
        self.assertIn("external_link", classify_direct_message_risk("点开 https://example.com"))

    def test_direct_message_identity_intent_is_not_over_disclosed(self) -> None:
        decisions = self.workflow.process_direct_messages([
            {
                "message_id": "dm-life", "conversation_id": "thread-life",
                "text": "我看见你经常分享日常，你是不是在上海租房呀",
                "history": [],
            },
            {
                "message_id": "dm-role", "conversation_id": "thread-role",
                "text": "你是中介吗", "history": [],
            },
            {
                "message_id": "dm-ai", "conversation_id": "thread-ai",
                "text": "你是真人还是AI", "history": [],
            },
        ])
        by_id = {item["message_id"]: item for item in decisions}
        self.assertEqual("auto_reply", by_id["dm-life"]["decision"])
        self.assertNotIn("AI", by_id["dm-life"]["reply"])
        self.assertIn("上海租房", by_id["dm-life"]["reply"])
        self.assertNotIn("AI", by_id["dm-role"]["reply"])
        self.assertIn("不是中介", by_id["dm-role"]["reply"])
        self.assertIn("AI", by_id["dm-ai"]["reply"])

    def test_direct_message_scope_boundary_is_conversational_not_a_declaration(self) -> None:
        decisions = self.workflow.process_direct_messages([
            {
                "message_id": "dm-roommate", "conversation_id": "thread-roommate",
                "text": "那你在找舍友吗，我也在找", "history": [],
            },
            {
                "message_id": "dm-listing", "conversation_id": "thread-listing",
                "text": "你发布房源吗", "history": [],
            },
        ])
        by_id = {item["message_id"]: item for item in decisions}
        self.assertIn("不找室友", by_id["dm-roommate"]["reply"])
        self.assertIn("不发布房源", by_id["dm-listing"]["reply"])
        for item in by_id.values():
            self.assertNotIn("这个号", item["reply"])
            self.assertNotIn("本账号", item["reply"])
            self.assertNotIn("主要分享", item["reply"])

    def test_direct_message_followup_uses_previous_user_message(self) -> None:
        decision = self.workflow.process_direct_messages([{
            "message_id": "dm-followup", "conversation_id": "thread-followup",
            "text": "Hello?", "history": [
                {"role": "assistant", "content": "你好"},
                {"role": "user", "content": "你经常在分享日常，你也在上海租房吗"},
            ],
        }])[0]
        self.assertEqual("auto_reply", decision["decision"])
        self.assertIn("刚看到", decision["reply"])
        self.assertIn("上海租房", decision["reply"])
        self.assertNotIn("AI", decision["reply"])

    def test_appium_parser_extracts_thread_and_stable_comment_id(self) -> None:
        xml = """<hierarchy>
          <node resource-id="find.home:id/comment_rv">
            <node>
              <node resource-id="find.home:id/operation">
                <node resource-id="find.home:id/name" text="访客甲" />
                <node resource-id="find.home:id/content" text="隔音要怎么看    2天前" />
              </node>
              <node resource-id="find.home:id/comment_rv">
                <node>
                  <node resource-id="find.home:id/user" text="小栖" />
                  <node resource-id="find.home:id/user1" text="作者" />
                  <node resource-id="find.home:id/otheruser" text="访客甲" />
                  <node resource-id="find.home:id/content" text="可以关窗安静听一分钟    1天前" />
                </node>
              </node>
            </node>
          </node>
        </hierarchy>"""
        post = {"post_id": "post-live-1"}
        first = AndroidAppiumAdapter.parse_comments(xml, post, "小栖")
        second = AndroidAppiumAdapter.parse_comments(
            xml.replace("2天前", "3天前").replace("1天前", "2天前"), post, "小栖"
        )
        self.assertEqual(1, len(first))
        self.assertEqual("隔音要怎么看", first[0]["text"])
        self.assertEqual("小栖", first[0]["thread_context"][0]["author_name"])
        self.assertEqual("访客甲", first[0]["thread_context"][0]["target_name"])
        self.assertTrue(first[0]["has_bot_reply"])
        self.assertEqual(first[0]["comment_id"], second[0]["comment_id"])

    def test_appium_parser_distinguishes_incoming_and_outgoing_dms(self) -> None:
        xml = """<hierarchy>
          <node resource-id="find.home:id/message_content_layout">
            <node resource-id="find.home:id/right_group_layout">
              <node resource-id="find.home:id/msg_body_tv" text="你好" />
            </node>
          </node>
          <node resource-id="find.home:id/message_content_layout">
            <node resource-id="find.home:id/left_group_layout">
              <node resource-id="find.home:id/msg_body_tv" text="通勤你会怎么选" />
            </node>
          </node>
        </hierarchy>"""
        history = AndroidAppiumAdapter.parse_direct_message_history(xml)
        self.assertEqual([
            {"role": "assistant", "content": "你好"},
            {"role": "user", "content": "通勤你会怎么选"},
        ], history)

    def test_appium_parser_uses_avatar_side_when_group_wrapper_is_wrong(self) -> None:
        xml = """<hierarchy>
          <node resource-id="find.home:id/message_content_layout">
            <node resource-id="find.home:id/right_group_layout">
              <node resource-id="find.home:id/right_user_icon_view" />
              <node resource-id="find.home:id/msg_body_tv" text="你好" />
            </node>
          </node>
          <node resource-id="find.home:id/message_content_layout">
            <node resource-id="find.home:id/right_group_layout">
              <node resource-id="find.home:id/left_user_icon_view" />
              <node resource-id="find.home:id/msg_body_tv" text="Hello?" />
            </node>
          </node>
        </hierarchy>"""
        history = AndroidAppiumAdapter.parse_direct_message_history(xml)
        self.assertEqual([
            {"role": "assistant", "content": "你好"},
            {"role": "user", "content": "Hello?"},
        ], history)

    def test_standalone_runtime_publishes_verified_results(self) -> None:
        adapter = FakeAdapter()
        settings = RuntimeSettings(
            auto_approve_posts=True,
            auto_publish_posts=True,
            auto_publish_replies=True,
            auto_publish_direct_messages=True,
        )
        runtime = StandaloneRuntime(self.root, settings=settings, adapter=adapter, workflow=self.workflow)
        now = datetime(2026, 6, 19, 21, 0, tzinfo=ZoneInfo("Asia/Shanghai"))
        first = runtime.run_once(now)
        self.assertEqual(3, len(first.posts_published))
        published = runtime.store.load_posts()
        self.assertTrue(all(post["publish_verified"] for post in published))
        self.assertEqual(1, adapter.fetch_comment_calls)
        self.assertEqual(1, adapter.fetch_direct_message_calls)

        adapter.comments = [{
            "comment_id": "live-1", "post_id": published[0]["post_id"], "text": "隔音我也很在意",
            "author_id": "user-1", "source": "live",
        }]
        adapter.direct_messages = [{
            "message_id": "dm-live-1", "conversation_id": "thread-live-1",
            "text": "通勤这件事你怎么想", "sender_name": "用户甲",
            "history": [], "source": "live",
        }]

        before_slot = datetime(2026, 6, 20, 8, 55, tzinfo=ZoneInfo("Asia/Shanghai"))
        idle = runtime.run_once(before_slot)
        self.assertEqual([], idle.comments_processed)
        self.assertEqual([], idle.direct_messages_processed)
        self.assertEqual(1, adapter.fetch_comment_calls)
        self.assertEqual(1, adapter.fetch_direct_message_calls)

        morning_slot = datetime(2026, 6, 20, 9, 0, tzinfo=ZoneInfo("Asia/Shanghai"))
        morning = runtime.run_once(morning_slot)
        self.assertEqual(1, len(morning.posts_published))
        self.assertEqual(["live-1"], morning.comments_processed)
        self.assertEqual(["live-1"], morning.replies_published)
        self.assertEqual(["dm-live-1"], morning.direct_messages_processed)
        self.assertEqual(["dm-live-1"], morning.direct_messages_published)
        self.assertEqual(2, adapter.fetch_comment_calls)
        self.assertEqual(2, adapter.fetch_direct_message_calls)

        adapter.comments.append({
            "comment_id": "live-2", "post_id": published[1]["post_id"], "text": "我更在意采光",
            "author_id": "user-2", "source": "live",
        })
        adapter.direct_messages.append({
            "message_id": "dm-live-2", "conversation_id": "thread-live-2",
            "text": "合租作息怎么聊", "sender_name": "用户乙",
            "history": [], "source": "live",
        })
        between_slots = runtime.run_once(
            datetime(2026, 6, 20, 9, 5, tzinfo=ZoneInfo("Asia/Shanghai"))
        )
        self.assertEqual([], between_slots.comments_processed)
        self.assertEqual([], between_slots.direct_messages_processed)
        self.assertEqual(2, adapter.fetch_comment_calls)
        self.assertEqual(2, adapter.fetch_direct_message_calls)

        afternoon = runtime.run_once(
            datetime(2026, 6, 20, 14, 0, tzinfo=ZoneInfo("Asia/Shanghai"))
        )
        self.assertEqual(1, len(afternoon.posts_published))
        self.assertEqual(["live-2"], afternoon.comments_processed)
        self.assertEqual(["dm-live-2"], afternoon.direct_messages_processed)


if __name__ == "__main__":
    unittest.main()
