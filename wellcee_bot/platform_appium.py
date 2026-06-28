from __future__ import annotations

import hashlib
import re
import subprocess
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Any

from .platform import PublishResult


class AndroidAppiumAdapter:
    """Android adapter calibrated against the logged-in Wellcee ``find.home`` app.

    Comment discovery only visits the logged-in account's own community page. It
    never scans the public feed, and a reply is only reported as published after
    the exact reply text is visible in the post's comment thread.
    """

    IDS = {
        "tab_me_container": "find.home:id/rlMine",
        "tab_me": "find.home:id/mine",
        "tab_message_container": "find.home:id/rlMessage",
        "tab_message": "find.home:id/message",
        "release": "find.home:id/release",
        "my_community": "find.home:id/community",
        "my_community_post": "find.home:id/post",
        "community_title": "find.home:id/title",
        "community_list": "find.home:id/rv",
        "community_post_title": "find.home:id/name",
        "post_title": "find.home:id/content_title",
        "post_content": "find.home:id/describle",
        "comment_list": "find.home:id/comment_rv",
        "comment_operation": "find.home:id/operation",
        "comment_author": "find.home:id/name",
        "comment_text": "find.home:id/content",
        "reply_author": "find.home:id/user",
        "reply_author_badge": "find.home:id/user1",
        "reply_target": "find.home:id/otheruser",
        "comment_bar": "find.home:id/comment_et",
        "comment_input": "find.home:id/text",
        "comment_cancel": "find.home:id/cancel",
        "comment_send": "find.home:id/confirm",
        "photo_select": "find.home:id/v_selector",
        "photo_done": "find.home:id/tv_done",
        "title": "find.home:id/etTitle",
        "content": "find.home:id/describle",
        "tag": "find.home:id/name",
        "publish": "find.home:id/publish",
        "conversation_list": "find.home:id/conversation_list",
        "conversation_item": "find.home:id/item_left",
        "conversation_title": "find.home:id/conversation_title",
        "conversation_preview": "find.home:id/conversation_last_msg",
        "chat_list": "find.home:id/chat_message_layout",
        "chat_message": "find.home:id/message_content_layout",
        "chat_left": "find.home:id/left_group_layout",
        "chat_right": "find.home:id/right_group_layout",
        "chat_left_user_icon": "find.home:id/left_user_icon_view",
        "chat_right_user_icon": "find.home:id/right_user_icon_view",
        "chat_body": "find.home:id/msg_body_tv",
        "chat_input": "find.home:id/chat_message_input",
        "chat_send": "find.home:id/send_btn",
    }
    DEFAULT_IMAGES = {
        "实用经验": "assets/posts/01-roommate-checklist.jpg",
        "生活观察": "assets/posts/02-moving-essentials.png",
        "社区互动": "assets/posts/03-commute-choice.jpg",
    }
    _TIME_SUFFIX = re.compile(
        r"\s+(?:刚刚|\d+\s*(?:秒|分钟|小时|天|周|月|年)前|\d{2}-\d{2}(?:\s+\d{2}:\d{2})?)\s*$"
    )

    def __init__(self, root: Path, settings: Any):
        self.root = root
        self.settings = settings
        self._driver = None

    @property
    def driver(self):
        if self._driver is None:
            try:
                from appium import webdriver
                from appium.options.android import UiAutomator2Options
            except ImportError as exc:
                raise RuntimeError("请安装 requirements-automation.txt 中的 Appium 依赖") from exc
            options = UiAutomator2Options().load_capabilities({
                "platformName": "Android",
                "appium:deviceName": self.settings.android_device,
                "appium:appPackage": self.settings.android_package,
                "appium:appActivity": self.settings.android_activity,
                "appium:noReset": True,
                "appium:automationName": "UiAutomator2",
                "appium:newCommandTimeout": 300,
                "appium:autoGrantPermissions": True,
            })
            self._driver = webdriver.Remote(self.settings.appium_server, options=options)
        return self._driver

    def fetch_comments(self, posts: list[dict[str, Any]]) -> list[dict[str, Any]]:
        if not posts:
            return []
        self._open_my_community()
        comments: list[dict[str, Any]] = []
        missing: list[str] = []
        for post in posts:
            title = (post.get("title") or post.get("topic") or "").strip()
            if not title or not self._open_own_post(title):
                missing.append(post["post_id"])
                continue
            self._scroll_to_comments()
            comments.extend(self._collect_comments(post))
            self.driver.back()
            self._wait_for_id(self.IDS["community_list"])
        if missing:
            raise RuntimeError("找不到已登记的本人帖子：" + ", ".join(missing))
        return comments

    def fetch_direct_messages(self) -> list[dict[str, Any]]:
        from appium.webdriver.common.appiumby import AppiumBy

        self._open_messages()
        conversations: list[tuple[str, str]] = []
        for item in self.driver.find_elements(AppiumBy.ID, self.IDS["conversation_item"]):
            titles = item.find_elements(AppiumBy.ID, self.IDS["conversation_title"])
            previews = item.find_elements(AppiumBy.ID, self.IDS["conversation_preview"])
            if titles:
                conversations.append((
                    (titles[0].text or "").strip(),
                    (previews[0].text or "").strip() if previews else "",
                ))

        messages: list[dict[str, Any]] = []
        for sender_name, preview in conversations:
            if not sender_name or not self._open_conversation(sender_name):
                continue
            parsed = self.parse_direct_message_history(self.driver.page_source)
            # A conversation needs a reply only when its latest text bubble is
            # incoming. The preview check prevents reacting to stale/off-screen
            # history and avoids answering our own latest message.
            if parsed and parsed[-1]["role"] == "user" and (
                not preview or parsed[-1]["content"] == preview
            ):
                current = parsed[-1]
                history = parsed[-7:-1]
                conversation_id = self._fingerprint("dm-conversation", sender_name)
                context_key = "\x1e".join(
                    f"{item['role']}:{item['content']}" for item in parsed[-4:]
                )
                messages.append({
                    "message_id": "wellcee-dm-" + self._fingerprint(
                        conversation_id, current["content"], context_key
                    ),
                    "conversation_id": conversation_id,
                    "text": current["content"],
                    "sender_id": self._fingerprint("dm-author", sender_name),
                    "sender_name": sender_name,
                    "history": history,
                    "is_self": False,
                    "source": "live",
                })
            self.driver.back()
            self._wait_for_id(self.IDS["conversation_list"])
        return messages

    def publish_post(self, post: dict[str, Any]) -> PublishResult:
        try:
            from appium.webdriver.common.appiumby import AppiumBy

            self._open_my_community()
            image = post.get("image_path") or self.DEFAULT_IMAGES.get(post.get("category"))
            if not image:
                return PublishResult(False, error="post_image_missing")
            image_path = Path(image)
            if not image_path.is_absolute():
                image_path = self.root / image_path
            # Push and index the file before opening Wellcee's picker. The
            # picker snapshots MediaStore when it opens and does not refresh
            # after a later MEDIA_SCANNER_SCAN_FILE broadcast.
            self._push_image(image_path)
            self._click(AppiumBy.ID, self.IDS["my_community_post"])
            self._dismiss_permission_dialogs()
            self._click(AppiumBy.ID, self.IDS["photo_select"])
            self._dismiss_permission_dialogs()
            if not self.driver.find_elements(AppiumBy.ID, self.IDS["title"]):
                self._click(AppiumBy.ID, self.IDS["photo_done"])
            self._wait_for_id(self.IDS["title"])
            title = post.get("title") or post["topic"]
            self._input(AppiumBy.ID, self.IDS["title"], title)
            self._input(AppiumBy.ID, self.IDS["content"], post["content"])
            tags = self.driver.find_elements(AppiumBy.ID, self.IDS["tag"])
            if tags:
                preferred = "#宅家日常" if post.get("category") == "生活观察" else ""
                next(
                    (item for item in tags if (item.text or "").strip() == preferred),
                    tags[0],
                ).click()
            self._click(AppiumBy.ID, self.IDS["publish"])
            time.sleep(5)
            self._open_my_community()
            verified = self._find_post_title(title) is not None
            if not verified:
                return PublishResult(False, error="publish_not_verified")
            return PublishResult(
                True,
                platform_id=self._fingerprint("post", title),
                verified=True,
            )
        except Exception as exc:
            return PublishResult(False, error=f"{type(exc).__name__}: {exc}")

    def publish_reply(self, post: dict[str, Any], decision: dict[str, Any]) -> PublishResult:
        try:
            from appium.webdriver.common.appiumby import AppiumBy

            self._open_my_community()
            title = (post.get("title") or post.get("topic") or "").strip()
            if not self._open_own_post(title):
                return PublishResult(False, error="own_post_not_found")
            self._scroll_to_comments()
            target = self._find_comment_element(
                decision.get("source_text", ""), decision.get("author_name")
            )
            if target is None:
                return PublishResult(False, error="source_comment_not_found")
            target.click()
            self._input(AppiumBy.ID, self.IDS["comment_input"], decision["reply"])
            self._click(AppiumBy.ID, self.IDS["comment_send"])
            time.sleep(2)
            self._scroll_to_comments()
            collected = self._collect_comments(post, max_swipes=4)
            verified = any(
                item.get("text") == decision.get("source_text", "").strip()
                and any(
                    nested.get("author_name") == self.settings.bot_author_id
                    and nested.get("text") == decision["reply"].strip()
                    for nested in item.get("thread_context", [])
                )
                for item in collected
            )
            if not verified:
                return PublishResult(False, error="reply_not_verified")
            return PublishResult(
                True,
                platform_id=self._fingerprint(
                    post["post_id"], decision["comment_id"], decision["reply"]
                ),
                verified=True,
            )
        except Exception as exc:
            return PublishResult(False, error=f"{type(exc).__name__}: {exc}")

    def publish_direct_message(self, decision: dict[str, Any]) -> PublishResult:
        try:
            from appium.webdriver.common.appiumby import AppiumBy

            sender_name = (decision.get("sender_name") or "").strip()
            if not sender_name:
                return PublishResult(False, error="dm_sender_missing")
            self._open_messages()
            if not self._open_conversation(sender_name):
                return PublishResult(False, error="dm_conversation_not_found")
            history = self.parse_direct_message_history(self.driver.page_source)
            if not history or history[-1]["role"] != "user":
                return PublishResult(False, error="dm_no_longer_awaiting_reply")
            if history[-1]["content"] != decision.get("source_text", "").strip():
                return PublishResult(False, error="dm_source_message_changed")

            self._input(AppiumBy.ID, self.IDS["chat_input"], decision["reply"])
            self._click(AppiumBy.ID, self.IDS["chat_send"])
            time.sleep(2)
            after = self.parse_direct_message_history(self.driver.page_source)
            verified = bool(
                after and after[-1]["role"] == "assistant"
                and after[-1]["content"] == decision["reply"].strip()
            )
            if not verified:
                return PublishResult(False, error="dm_reply_not_verified")
            return PublishResult(
                True,
                platform_id=self._fingerprint(
                    decision["conversation_id"], decision["message_id"], decision["reply"]
                ),
                verified=True,
            )
        except Exception as exc:
            return PublishResult(False, error=f"{type(exc).__name__}: {exc}")

    @classmethod
    def parse_comments(
        cls, page_source: str, post: dict[str, Any], bot_author: str = ""
    ) -> list[dict[str, Any]]:
        root = ET.fromstring(page_source)
        parent = {child: node for node in root.iter() for child in node}
        outer_lists = []
        for node in root.iter():
            if node.attrib.get("resource-id") != cls.IDS["comment_list"]:
                continue
            if any(
                child.attrib.get("resource-id") == cls.IDS["comment_operation"]
                for child in node.iter()
            ):
                outer_lists.append(node)

        results: list[dict[str, Any]] = []
        seen: set[str] = set()
        for comment_list in outer_lists:
            for operation in comment_list.iter():
                if operation.attrib.get("resource-id") != cls.IDS["comment_operation"]:
                    continue
                author_node = cls._first_descendant(operation, cls.IDS["comment_author"])
                text_node = cls._first_descendant(operation, cls.IDS["comment_text"])
                if author_node is None or text_node is None:
                    continue
                author = author_node.attrib.get("text", "").strip()
                text = cls.clean_comment_text(text_node.attrib.get("text", ""))
                if not author or not text:
                    continue
                identity = cls._fingerprint(post["post_id"], author, text)
                if identity in seen:
                    continue
                seen.add(identity)

                container = parent.get(operation)
                thread: list[dict[str, str]] = []
                if container is not None:
                    for nested in container:
                        if nested.attrib.get("resource-id") != cls.IDS["comment_list"]:
                            continue
                        for reply_node in list(nested):
                            reply_author = cls._first_descendant(reply_node, cls.IDS["reply_author"])
                            reply_text = cls._first_descendant(reply_node, cls.IDS["comment_text"])
                            if reply_author is None or reply_text is None:
                                continue
                            reply_target = cls._first_descendant(reply_node, cls.IDS["reply_target"])
                            thread.append({
                                "author_name": reply_author.attrib.get("text", "").strip(),
                                "text": cls.clean_comment_text(reply_text.attrib.get("text", "")),
                                "target_name": (
                                    reply_target.attrib.get("text", "").strip()
                                    if reply_target is not None else ""
                                ),
                            })

                results.append({
                    "comment_id": f"wellcee-{identity}",
                    "post_id": post["post_id"],
                    "text": text,
                    "author_id": cls._fingerprint("author", author),
                    "author_name": author,
                    "parent_id": None,
                    "thread_context": thread,
                    "has_bot_reply": any(
                        bool(bot_author) and item.get("author_name") == bot_author
                        for item in thread
                    ),
                    "is_self": bool(bot_author and author == bot_author),
                    "source": "live",
                })
        return results

    def _collect_comments(
        self, post: dict[str, Any], max_swipes: int = 6
    ) -> list[dict[str, Any]]:
        """Collect top-level comments and nested replies across the thread."""
        merged: dict[str, dict[str, Any]] = {}
        size = self.driver.get_window_size()
        for index in range(max_swipes + 1):
            for item in self.parse_comments(
                self.driver.page_source, post, self.settings.bot_author_id
            ):
                current = merged.get(item["comment_id"])
                if current is None or len(item.get("thread_context", [])) > len(
                    current.get("thread_context", [])
                ):
                    merged[item["comment_id"]] = item
            if index == max_swipes:
                break
            self.driver.swipe(
                size["width"] // 2,
                int(size["height"] * 0.84),
                size["width"] // 2,
                int(size["height"] * 0.37),
                400,
            )
            time.sleep(0.5)
        return list(merged.values())

    @classmethod
    def parse_direct_message_history(cls, page_source: str) -> list[dict[str, str]]:
        root = ET.fromstring(page_source)
        history: list[dict[str, str]] = []
        for message in root.iter():
            if message.attrib.get("resource-id") != cls.IDS["chat_message"]:
                continue
            body = cls._first_descendant(message, cls.IDS["chat_body"])
            if body is None:
                continue
            # Wellcee 4.x sometimes wraps both incoming and outgoing bubbles
            # in ``right_group_layout``. The avatar side is the stable signal:
            # a left avatar means the message came from the other user.
            left_icon = cls._first_descendant(message, cls.IDS["chat_left_user_icon"])
            right_icon = cls._first_descendant(message, cls.IDS["chat_right_user_icon"])
            left = cls._first_descendant(message, cls.IDS["chat_left"])
            right = cls._first_descendant(message, cls.IDS["chat_right"])
            if left_icon is not None:
                role = "user"
            elif right_icon is not None:
                role = "assistant"
            elif left is not None:
                role = "user"
            elif right is not None:
                role = "assistant"
            else:
                continue
            content = (body.attrib.get("text") or "").strip()
            if content:
                history.append({
                    "role": role,
                    "content": content,
                })
        return history

    @classmethod
    def clean_comment_text(cls, value: str) -> str:
        return cls._TIME_SUFFIX.sub("", value.replace("\u00a0", " ").strip()).strip()

    @staticmethod
    def _first_descendant(node: ET.Element, resource_id: str) -> ET.Element | None:
        return next(
            (item for item in node.iter() if item.attrib.get("resource-id") == resource_id),
            None,
        )

    def _open_my_community(self) -> None:
        from appium.webdriver.common.appiumby import AppiumBy

        driver = self.driver
        component = f"{self.settings.android_package}/{self.settings.android_activity}"
        subprocess.run([
            "adb", "-s", self.settings.android_device, "shell", "am", "start",
            "-n", component,
        ], check=True, stdout=subprocess.DEVNULL)
        self._dismiss_permission_dialogs()
        self._raise_if_login_required()
        self._return_to_main_tabs()
        self._wait_for_id(self.IDS["tab_me"])
        containers = driver.find_elements(AppiumBy.ID, self.IDS["tab_me_container"])
        if containers:
            containers[0].click()
        else:
            self._click(AppiumBy.ID, self.IDS["tab_me"])
        self._raise_if_login_required()
        self._click(AppiumBy.ID, self.IDS["my_community"])
        self._wait_for_id(self.IDS["community_list"])

    def _open_messages(self) -> None:
        from appium.webdriver.common.appiumby import AppiumBy

        driver = self.driver
        component = f"{self.settings.android_package}/{self.settings.android_activity}"
        subprocess.run([
            "adb", "-s", self.settings.android_device, "shell", "am", "start",
            "-n", component,
        ], check=True, stdout=subprocess.DEVNULL)
        self._dismiss_permission_dialogs()
        self._raise_if_login_required()
        self._return_to_main_tabs()
        containers = driver.find_elements(AppiumBy.ID, self.IDS["tab_message_container"])
        if containers:
            containers[0].click()
        else:
            self._click(AppiumBy.ID, self.IDS["tab_message"])
        time.sleep(1)
        # Wellcee may show its rental-safety notice on the first visit.
        notices = driver.find_elements(AppiumBy.ID, "find.home:id/sure")
        if notices and (not driver.find_elements(AppiumBy.ID, self.IDS["conversation_list"])):
            notices[-1].click()
        self._wait_for_id(self.IDS["conversation_list"])

    def _open_conversation(self, sender_name: str) -> bool:
        from appium.webdriver.common.appiumby import AppiumBy

        for item in self.driver.find_elements(AppiumBy.ID, self.IDS["conversation_item"]):
            titles = item.find_elements(AppiumBy.ID, self.IDS["conversation_title"])
            if titles and (titles[0].text or "").strip() == sender_name:
                item.click()
                self._wait_for_id(self.IDS["chat_list"])
                return True
        return False

    def _open_own_post(self, title: str) -> bool:
        element = self._find_post_title(title)
        if element is None:
            return False
        # The title itself is not marked clickable, but tapping its centre is
        # dispatched to the clickable post card. UiAutomator2 element-scoped
        # XPath does not reliably support the ancestor axis on this app.
        element.click()
        self._wait_for_id(self.IDS["post_title"])
        return True

    def _find_post_title(self, title: str):
        from appium.webdriver.common.appiumby import AppiumBy

        for _ in range(6):
            for element in self.driver.find_elements(
                AppiumBy.ID, self.IDS["community_post_title"]
            ):
                if (element.text or "").strip() == title:
                    return element
            size = self.driver.get_window_size()
            self.driver.swipe(
                size["width"] // 2,
                int(size["height"] * 0.78),
                size["width"] // 2,
                int(size["height"] * 0.35),
                350,
            )
        return None

    def _find_comment_element(self, text: str, author: str | None):
        from appium.webdriver.common.appiumby import AppiumBy

        expected = self.clean_comment_text(text)
        for operation in self.driver.find_elements(
            AppiumBy.ID, self.IDS["comment_operation"]
        ):
            names = operation.find_elements(AppiumBy.ID, self.IDS["comment_author"])
            if author and not any((item.text or "").strip() == author for item in names):
                continue
            for element in operation.find_elements(AppiumBy.ID, self.IDS["comment_text"]):
                if self.clean_comment_text(element.text or "") == expected:
                    return element
        return None

    def _scroll_to_comments(self) -> None:
        from appium.webdriver.common.appiumby import AppiumBy

        size = self.driver.get_window_size()
        for _ in range(5):
            if self.driver.find_elements(AppiumBy.ID, self.IDS["comment_list"]):
                return
            self.driver.swipe(
                size["width"] // 2,
                int(size["height"] * 0.80),
                size["width"] // 2,
                int(size["height"] * 0.35),
                400,
            )
        if self.driver.find_elements(AppiumBy.ID, self.IDS["post_title"]):
            return
        raise RuntimeError("帖子详情中未找到评论列表")

    def _wait_for_id(self, resource_id: str, timeout: float = 12) -> None:
        from appium.webdriver.common.appiumby import AppiumBy
        from selenium.webdriver.support import expected_conditions as conditions
        from selenium.webdriver.support.ui import WebDriverWait

        WebDriverWait(self.driver, timeout).until(
            conditions.presence_of_element_located((AppiumBy.ID, resource_id))
        )

    def _click(self, by: str, value: str, timeout: float = 12) -> None:
        from selenium.webdriver.support import expected_conditions as conditions
        from selenium.webdriver.support.ui import WebDriverWait

        WebDriverWait(self.driver, timeout).until(
            conditions.element_to_be_clickable((by, value))
        ).click()

    def _input(self, by: str, value: str, text: str) -> None:
        from selenium.webdriver.support import expected_conditions as conditions
        from selenium.webdriver.support.ui import WebDriverWait

        element = WebDriverWait(self.driver, 12).until(
            conditions.presence_of_element_located((by, value))
        )
        element.clear()
        element.send_keys(text)

    def _dismiss_permission_dialogs(self) -> None:
        """Allow Android runtime permission prompts that can cover Wellcee.

        UiAutomator2 sees the permission controller as the active activity, so
        waiting for Wellcee resource IDs will time out unless these are handled
        first. We only tap standard Android permission buttons, not app content.
        """
        from appium.webdriver.common.appiumby import AppiumBy

        allow_ids = (
            "com.android.permissioncontroller:id/permission_allow_foreground_only_button",
            "com.android.permissioncontroller:id/permission_allow_button",
            "com.android.permissioncontroller:id/permission_allow_one_time_button",
        )
        allow_texts = (
            "While using the app",
            "Allow",
            "允许",
            "使用应用时允许",
            "仅在使用中允许",
        )
        for _ in range(4):
            clicked = False
            for resource_id in allow_ids:
                buttons = self.driver.find_elements(AppiumBy.ID, resource_id)
                if buttons:
                    buttons[0].click()
                    time.sleep(1)
                    clicked = True
                    break
            if clicked:
                continue
            for text in allow_texts:
                buttons = self.driver.find_elements(
                    AppiumBy.XPATH, f'//*[@text="{text}"]'
                )
                if buttons:
                    buttons[0].click()
                    time.sleep(1)
                    clicked = True
                    break
            if not clicked:
                return

    def _return_to_main_tabs(self) -> None:
        from appium.webdriver.common.appiumby import AppiumBy

        for _ in range(4):
            if (
                self.driver.find_elements(AppiumBy.ID, self.IDS["tab_me"])
                or self.driver.find_elements(AppiumBy.ID, self.IDS["tab_me_container"])
            ):
                return
            self.driver.back()
            time.sleep(1)
            self._dismiss_permission_dialogs()
            self._raise_if_login_required()

    def _raise_if_login_required(self) -> None:
        activity = getattr(self.driver, "current_activity", "") or ""
        if "Login" in activity or "login" in activity:
            raise RuntimeError("login_required: Wellcee 当前在登录页，请先在模拟器中重新登录“小栖”账号")
        page = self.driver.page_source
        if (
            "find.home:id/login_type" in page
            or "find.home:id/phone" in page
            or "手机号登录" in page
        ):
            raise RuntimeError("login_required: Wellcee 当前在登录页，请先在模拟器中重新登录“小栖”账号")

    def _push_image(self, path: Path) -> None:
        if not path.exists():
            raise FileNotFoundError(path)
        target = f"/sdcard/DCIM/Camera/{path.name}"
        subprocess.run(
            ["adb", "-s", self.settings.android_device, "push", str(path), target],
            check=True,
        )
        subprocess.run([
            "adb", "-s", self.settings.android_device, "shell", "am", "broadcast",
            "-a", "android.intent.action.MEDIA_SCANNER_SCAN_FILE", "-d", f"file://{target}",
        ], check=True)
        # The broadcast returns before MediaStore ordering is refreshed. Opening
        # Wellcee's picker immediately can therefore select yesterday's first
        # thumbnail instead of the newly pushed file.
        time.sleep(3)

    @staticmethod
    def _fingerprint(*parts: str) -> str:
        value = "\x1f".join(str(part).strip() for part in parts)
        return hashlib.sha256(value.encode("utf-8")).hexdigest()[:20]

    def close(self) -> None:
        if self._driver is not None:
            self._driver.quit()
            self._driver = None
