from __future__ import annotations

import json
import os
import urllib.request
from typing import Protocol

from .prompts import SYSTEM_PROMPT, dm_prompt, post_prompt, reply_prompt


class ContentProvider(Protocol):
    def create_post(self, category: str, topic: str, recent_topics: list[str]) -> str: ...
    def create_reply(self, post: str, comment: str) -> str: ...
    def create_dm_reply(self, history: list[dict[str, str]], message: str) -> dict[str, object]: ...


class DemoProvider:
    POSTS = {
        "看房检查清单": "我看房最容易被“看起来挺新”带跑注意力。真要记，我只留三行：窗关上后吵不吵、白天不开灯够不够亮、行李箱有没有地方塞。写太多，最后反而一套都记不住。",
        "合租前需要确认的问题": "合租前最难聊的，好像都不是房租。朋友临时来住一晚算不算打扰，厨房用完多久收，空调费又怎么分。我有点怕把话说得像立规矩，但一直靠猜更累。早说几分钟，总比住进去以后互相憋着强。",
        "通勤和租金如何取舍": "我算房租时会偷偷加一笔“折腾费”：要不要换乘、出站还走多久、下雨天那段路烦不烦。便宜几百块当然香，但每天回家都像闯关的话，我大概坚持不了太久。预算和舒服很难一起赢，我先保住下班后的耐心。",
        "公共空间的使用习惯": "如果晚上十一点洗衣机还在转，算正常生活还是有点吵？这种小事挺微妙，忍一次没什么，忍久了又容易突然爆发。我更喜欢一开始随口问清安静时段，不用写成十条公约。",
        "搬家后的收纳顺序": "假设今晚刚搬完，我大概不会逞强收完整间房。先找出充电器、洗漱包、明天穿的衣服，再给床腾出一块能睡的地方，其他箱子先装看不见。第一晚能正常活着就算赢。",
        "工作日通勤体感": "同样写着 40 分钟，直达和换两次线根本不是同一种 40 分钟。我有点受不了刚坐下又要起身，站内再走一大圈更消耗。对我来说，少一次换乘比少五分钟更实在。下班已经够累了，先少折腾一点。",
        "能接受多长通勤": "我先投一票：单程 45 分钟差不多是我的心理线，但前提是别换太多次。直达还能发会儿呆，一路掐着点换乘，回家只想瘫着。有人能接受一个多小时吗？想知道靠什么撑住的。",
        "找室友最看重什么": "“好相处”这三个字太宽了，我反而想知道很碎的事：几点睡、做完饭会不会马上收、心里不舒服是当场说还是先冷静。我不要求习惯一样，但希望不用天天猜。找室友时，你最先问哪一句？",
        "公共用品如何分摊": "纸巾和清洁剂看着都是小钱，却很容易变成“怎么又是我在买”。我有点偏向每月放一小笔公共预算，省得每张小票都算；但用量差太多时，平均分又不太公平。你们家是怎么分的？",
    }
    REPEAT_TOPIC_POSTS = {
        "实用经验": "我现在看租金不会只看数字，会顺手把早高峰路线也搜一遍。多一次换乘、出站还要走十几分钟，这些都算隐形成本。预算差不多时，我会优先选回家路上少折腾的。",
        "生活观察": "搬进合租房后，我越来越觉得公共区不是越干净越好，而是大家对“什么时候该收”有差不多的预期。厨房台面、快递盒、晾衣架，这些小地方最容易看出节奏合不合。",
        "社区互动": "合租里最容易低估的费用，可能不是水电，而是那些谁都用一点的东西。清洁剂、纸巾、垃圾袋要不要设公共预算，还是谁用完谁买？我有点想听听不同做法。",
    }

    def create_post(self, category: str, topic: str, recent_topics: list[str]) -> str:
        if topic in recent_topics:
            return self.REPEAT_TOPIC_POSTS[category]
        return self.POSTS[topic]

    def create_reply(self, post: str, comment: str) -> str:
        if "还有什么" in comment or "还有哪些" in comment:
            return "我还会问洗衣晾晒和几点后尽量安静。一次全问完有点像面试，慢慢聊就好。"
        if "采光" in comment or "隔音" in comment:
            return "我大概先看隔音，灯能补一点亮，半夜的楼道声是真的躲不开。"
        if "分钟" in comment or "通勤" in comment:
            return "换两次线的话，我大概先投降了。直达 45 分钟倒还能聊。"
        return "这个我会记进入住前的问题里。比一句“都可以”有用多了。"

    def create_dm_reply(self, history: list[dict[str, str]], message: str) -> dict[str, object]:
        normalized = message.strip().rstrip("?？!！~～ ")
        if normalized.lower() == "hello" and history:
            previous = next(
                (item["content"] for item in reversed(history) if item.get("role") == "user"),
                "",
            )
            if "上海租房" in previous or "分享日常" in previous:
                return {"reply": "在的，刚看到。上海租房这些事确实聊得比较多，通勤、合租，哪一项都够人纠结半天。"}
        if normalized in {"你好", "你好呀", "在吗", "嗨"} or normalized.lower() in {"hi", "hello"}:
            return {"reply": "你好呀，我是小栖，看到消息了。"}
        if "上海租房" in message and any(word in message for word in ("是不是", "经常分享", "日常")):
            return {"reply": "嗯，主要就是上海租房和打工生活这条线，通勤、合租这些写得比较多。"}
        if any(word in message for word in ("找室友", "找舍友", "缺室友", "招室友")):
            return {"reply": "我这边暂时不找室友哈，不过找室友确实得先把作息和卫生习惯聊清楚，不然后面挺磨人的。祝你早点碰到合适的～"}
        if any(word in message for word in ("发布房源", "发房源吗", "有房源吗")):
            return {"reply": "我不发布房源哈，你要是正在找，可以先把预算和通勤范围定下来，会好筛很多。"}
        if "中介" in message or "你是房东" in message:
            return {"reply": "不是中介哈。"}
        if any(word in message for word in ("机器人", "AI", "ai", "真人", "自动回复", "谁在运营", "你是谁")):
            return {"reply": "主页有标明，这是个 AI 辅助的租房生活分享账号。"}
        if "怎么选" in message or "怎么想" in message:
            return {"reply": "我会先看每天最折腾的那一段，再决定那点房租值不值得省。"}
        if "谢谢" in message:
            return {"reply": "不客气，我也只是把容易忘的小事先记下来。"}
        if "通勤" in message:
            return {"reply": "对我来说，换乘次数比总分钟数更影响心情。"}
        return {"reply": "我明白你的意思了，这个我会先记下来。"}


class ChatCompletionsProvider:
    def __init__(self, url: str, api_key: str, model: str):
        self.url = url
        self.api_key = api_key
        self.model = model

    @classmethod
    def from_env(cls) -> "ChatCompletionsProvider | None":
        url, key, model = (os.getenv("LLM_API_URL"), os.getenv("LLM_API_KEY"), os.getenv("LLM_MODEL"))
        return cls(url, key, model) if url and key and model else None

    def _call(self, user_prompt: str, field: str) -> str:
        value = self._call_json(user_prompt).get(field)
        if not isinstance(value, str):
            raise ValueError(f"LLM field {field} is not text")
        return value.strip()

    def _call_json(self, user_prompt: str) -> dict[str, object]:
        body = json.dumps({
            "model": self.model,
            "temperature": 0.7,
            "response_format": {"type": "json_object"},
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": user_prompt},
            ],
        }).encode()
        request = urllib.request.Request(
            self.url,
            data=body,
            headers={"Authorization": f"Bearer {self.api_key}", "Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(request, timeout=30) as response:
            payload = json.load(response)
        content = payload["choices"][0]["message"]["content"]
        value = json.loads(content)
        if not isinstance(value, dict):
            raise ValueError("LLM response is not a JSON object")
        return value

    def create_post(self, category: str, topic: str, recent_topics: list[str]) -> str:
        return self._call(post_prompt(category, topic, recent_topics), "content")

    def create_reply(self, post: str, comment: str) -> str:
        return self._call(reply_prompt(post, comment), "reply")

    def create_dm_reply(self, history: list[dict[str, str]], message: str) -> dict[str, object]:
        return self._call_json(dm_prompt(history, message))
