from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class IncomingMessage:
    source: str
    channel: str
    author: str
    content: str
    is_owner: bool = False
    is_bot: bool = False
    mentions_iris: bool = False
    replies_to_iris: bool = False
    is_dedicated_channel: bool = False


@dataclass(frozen=True)
class ReplyDecision:
    should_reply: bool
    priority: int
    reason: str


def decide_reply(message: IncomingMessage) -> ReplyDecision:
    text = message.content.strip()
    if not text:
        return ReplyDecision(False, 0, "empty message")
    if message.is_bot and message.author not in {"レム", "Rem"}:
        return ReplyDecision(False, 0, "ignore other bots to avoid loops")
    if message.mentions_iris or message.replies_to_iris:
        return ReplyDecision(True, 100, "mention or reply to Iris")
    if message.is_owner and message.is_dedicated_channel:
        return ReplyDecision(True, 90, "owner conversation in dedicated channel")
    if message.is_owner and any(mark in text for mark in ("?", "？", "して", "教えて", "お願い")):
        return ReplyDecision(True, 80, "owner question or request")
    if any(word in text for word in ("おはよう", "こんにちは", "こんばんは", "イリス", "アヤメ", "おちゃ")):
        return ReplyDecision(True, 50, "greeting or call")
    return ReplyDecision(False, 0, "no reply needed")
