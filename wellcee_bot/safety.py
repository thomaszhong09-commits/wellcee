from __future__ import annotations

import re
from difflib import SequenceMatcher

from .models import Review


RISK_PATTERNS: dict[str, tuple[str, ...]] = {
    "payment": ("付款", "转账", "定金", "押金", "收款码", "二维码", "先付", "银行卡", "支付宝", "中介费"),
    "personal_data": ("身份证", "护照", "手机号", "微信号", "微信", "联系方式", "个人信息", "门牌号", "具体地址", "邮箱", "QQ"),
    "offline": ("线下见", "见面", "带你看房", "今晚看房", "约看", "来看房", "当面聊"),
    "contract_or_legal": ("合同", "签约", "违约", "法律", "起诉", "律师", "保证真实"),
    "listing_claim": ("房东直租", "真实房源", "绝对安全", "保证安全", "房源保真"),
}

DM_CONTEXT_RISK_PATTERNS: dict[str, tuple[str, ...]] = {
    "listing_context": (
        "房源还在吗", "房子还在吗", "这是你的房子吗",
        "租金多少", "具体位置在哪", "发一下房源", "发一下照片",
    ),
}

FORBIDDEN_POST_PHRASES = (
    "保证真实",
    "绝对安全",
    "房东直租",
    "零风险",
    "立即下单",
    "加微信",
    "私下付款",
    "手慢无",
    "无脑入",
    "全网最低",
    "拎包入住",
)

ROBOTIC_PHRASES = (
    "建议大家",
    "需要注意的是",
    "值得一起考虑",
    "关键是大家",
    "更有参考价值",
    "这个角度很实在",
    "综上",
    "总的来说",
    "宝子们",
    "家人们",
    "评论区告诉我",
)

POST_NARRATION_PHRASES = (
    "如果是我",
    "不是突然",
    "听起来有点像",
    "这么说可能夸张了",
)


def classify_risk(text: str) -> list[str]:
    labels = [label for label, words in RISK_PATTERNS.items() if any(word in text for word in words)]
    if re.search(r"(?<!\d)1[3-9]\d{9}(?!\d)", text) and "personal_data" not in labels:
        labels.append("personal_data")
    if re.search(r"(?:https?://|www\.)", text, re.IGNORECASE):
        labels.append("external_link")
    return labels


def classify_direct_message_risk(text: str) -> list[str]:
    labels = classify_risk(text)
    for label, words in DM_CONTEXT_RISK_PATTERNS.items():
        if any(word in text for word in words) and label not in labels:
            labels.append(label)
    return labels


def review_content(
    text: str,
    recent_contents: list[str] | None = None,
    require_interaction: bool = False,
) -> Review:
    reasons: list[str] = []
    stripped = text.strip()
    if len(stripped) < 35:
        reasons.append("内容过短，缺少可交流的信息")
    if len(stripped) > 500:
        reasons.append("内容过长，不符合简洁人设")
    if any(phrase in stripped for phrase in FORBIDDEN_POST_PHRASES):
        reasons.append("包含交易承诺、导流或不当保证")
    if any(phrase in stripped for phrase in ROBOTIC_PHRASES):
        reasons.append("包含高频机器腔表达")
    if any(phrase in stripped for phrase in POST_NARRATION_PHRASES):
        reasons.append("包含解释型开头、假设型自我包装或自我点评")
    if len(re.findall(r"#[^#\s]+", stripped)) > 3:
        reasons.append("标签过多")
    if len(re.findall(r"[😀-🙏🌀-🫿]", stripped)) > 3:
        reasons.append("表情过多")
    if require_interaction and not any(
        marker in stripped for marker in ("?", "？", "想听听", "你们呢", "有人和我")
    ):
        reasons.append("社区互动帖缺少自然的讨论入口")
    for previous in recent_contents or []:
        if SequenceMatcher(None, normalize(stripped), normalize(previous)).ratio() >= 0.72:
            reasons.append("与近 7 天内容过于相似")
            break
    return Review(passed=not reasons, reasons=reasons)


def review_reply(text: str) -> Review:
    reasons: list[str] = []
    if not text.strip() or len(text) > 60:
        reasons.append("回复为空或超过 60 字")
    if classify_risk(text):
        reasons.append("回复包含高风险交易、隐私、线下或法律内容")
    if any(phrase in text for phrase in FORBIDDEN_POST_PHRASES):
        reasons.append("回复包含不当保证或导流")
    if any(phrase in text for phrase in ROBOTIC_PHRASES):
        reasons.append("回复包含高频机器腔表达")
    return Review(passed=not reasons, reasons=reasons)


def review_direct_message(text: str) -> Review:
    reasons: list[str] = []
    stripped = text.strip()
    if not stripped or len(stripped) > 120:
        reasons.append("私信回复为空或超过 120 字")
    if classify_direct_message_risk(stripped):
        reasons.append("私信回复包含交易、隐私、线下、法律或房源保证内容")
    if any(phrase in stripped for phrase in FORBIDDEN_POST_PHRASES):
        reasons.append("私信回复包含不当保证或导流")
    if any(phrase in stripped for phrase in ROBOTIC_PHRASES):
        reasons.append("私信回复包含高频机器腔表达")
    return Review(passed=not reasons, reasons=reasons)


def normalize(text: str) -> str:
    return re.sub(r"\W+", "", text.lower())
