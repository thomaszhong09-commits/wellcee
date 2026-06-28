from __future__ import annotations

import argparse
import json
import os
from datetime import date
from pathlib import Path

from .storage import Store
from .workflow import Workflow
from .runtime import StandaloneRuntime


ROOT = Path(os.getenv("WELLCEE_ROOT", Path.cwd())).expanduser().resolve()


def parser() -> argparse.ArgumentParser:
    command = argparse.ArgumentParser(description="Wellcee 社区 AI Bot Workflow")
    subs = command.add_subparsers(dest="command", required=True)
    subs.add_parser("init", help="初始化本地数据目录")
    generate = subs.add_parser("generate-posts", help="生成每日三条帖子草稿")
    generate.add_argument("--date", default=date.today().isoformat())
    subs.add_parser("queue", help="查看帖子和回复审核队列")
    approve = subs.add_parser("approve-post", help="人工批准帖子")
    approve.add_argument("post_id")
    published = subs.add_parser("mark-published", help="登记人工发布结果")
    published.add_argument("post_id")
    published.add_argument("--url", required=True)
    comments = subs.add_parser("process-comments", help="处理评论 JSON")
    comments.add_argument("file", type=Path)
    direct_messages = subs.add_parser("process-dms", help="处理私信 JSON")
    direct_messages.add_argument("file", type=Path)
    reply_published = subs.add_parser("mark-reply-published", help="登记回复已发布")
    reply_published.add_argument("comment_id")
    reply_published.add_argument("--platform-id")
    reply_published.add_argument("--verified", action="store_true")
    dm_published = subs.add_parser("mark-dm-published", help="登记私信回复已发布")
    dm_published.add_argument("message_id")
    dm_published.add_argument("--platform-id")
    dm_published.add_argument("--verified", action="store_true")
    subs.add_parser("run-once", help="独立运行一个调度与评论巡检周期")
    subs.add_parser("daemon", help="持续运行独立 Bot 服务")
    subs.add_parser("doctor", help="检查独立运行环境与自动化配置")
    return command


def main() -> None:
    args = parser().parse_args()
    store = Store(ROOT)
    workflow = Workflow(ROOT)
    try:
        if args.command == "init":
            store.init()
            result = {"status": "initialized", "data_dir": str(store.data_dir)}
        elif args.command == "generate-posts":
            result = workflow.generate_daily_posts(date.fromisoformat(args.date))
        elif args.command == "queue":
            result = {
                "posts": [p for p in store.load_posts() if p["status"] != "published"],
                "replies": [
                    r for r in store.load_replies()
                    if r["status"] != "published" and r.get("source", "live") != "demo"
                ],
                "demo_replies": [
                    r for r in store.load_replies()
                    if r["status"] != "published" and r.get("source") == "demo"
                ],
                "direct_messages": [
                    item for item in store.load_direct_messages()
                    if item["status"] != "published" and item.get("source", "live") != "demo"
                ],
                "demo_direct_messages": [
                    item for item in store.load_direct_messages()
                    if item["status"] != "published" and item.get("source") == "demo"
                ],
            }
        elif args.command == "approve-post":
            result = workflow.update_post(args.post_id, "approve")
        elif args.command == "mark-published":
            result = workflow.update_post(args.post_id, "published", args.url)
        elif args.command == "mark-reply-published":
            result = workflow.mark_reply_published(args.comment_id, args.platform_id, args.verified)
        elif args.command == "mark-dm-published":
            result = workflow.mark_direct_message_published(args.message_id, args.platform_id, args.verified)
        elif args.command == "run-once":
            result = StandaloneRuntime(ROOT).run_once().to_dict()
        elif args.command == "doctor":
            result = StandaloneRuntime(ROOT).doctor()
        elif args.command == "daemon":
            StandaloneRuntime(ROOT).serve_forever()
            return
        elif args.command == "process-comments":
            comments = json.loads(args.file.read_text(encoding="utf-8"))
            if not isinstance(comments, list):
                raise ValueError("评论文件顶层必须是数组")
            result = workflow.process_comments(comments)
        else:
            messages = json.loads(args.file.read_text(encoding="utf-8"))
            if not isinstance(messages, list):
                raise ValueError("私信文件顶层必须是数组")
            result = workflow.process_direct_messages(messages)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (ValueError, OSError, json.JSONDecodeError) as exc:
        raise SystemExit(f"错误：{exc}") from exc
