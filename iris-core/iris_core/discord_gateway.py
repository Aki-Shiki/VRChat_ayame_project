from __future__ import annotations

from dataclasses import dataclass, field
from typing import Any, Iterable

from .policy import IncomingMessage, ReplyDecision, decide_reply


@dataclass(frozen=True)
class GatewayConfig:
    bot_user_id: str
    owner_user_id: str
    guild_id: str
    channel_names: dict[str, str]
    dedicated_channel_id: str
    immediate_min_priority: int = 90


@dataclass(frozen=True)
class GatewayEvent:
    message_id: str
    channel_id: str
    message: IncomingMessage
    decision: ReplyDecision
    immediate: bool = False


@dataclass
class MessageDeduplicator:
    """Small in-memory guard; production state belongs in SQLite."""

    seen: set[str] = field(default_factory=set)

    def accept(self, message_id: str) -> bool:
        if message_id in self.seen:
            return False
        self.seen.add(message_id)
        return True


def normalize_message_create(payload: dict[str, Any], config: GatewayConfig) -> GatewayEvent | None:
    """Normalize a Discord MESSAGE_CREATE payload without touching the network.

    The future discord.py adapter will pass ``message`` data in this shape.
    Returning ``None`` means the event is outside Iris's configured scope.
    """

    if str(payload.get("guild_id", "")) != config.guild_id:
        return None

    channel_id = str(payload.get("channel_id", ""))
    channel_name = config.channel_names.get(channel_id)
    if channel_name is None:
        return None

    author = payload.get("author") or {}
    author_id = str(author.get("id", ""))
    if not author_id or author_id == config.bot_user_id:
        return None

    mentions = payload.get("mentions") or []
    mentions_iris = any(str(user.get("id", "")) == config.bot_user_id for user in mentions)
    content = str(payload.get("content") or "")
    if f"<@{config.bot_user_id}>" in content or f"<@!{config.bot_user_id}>" in content:
        mentions_iris = True

    referenced = payload.get("referenced_message") or {}
    referenced_author = referenced.get("author") or {}
    replies_to_iris = str(referenced_author.get("id", "")) == config.bot_user_id

    message = IncomingMessage(
        source="discord-gateway",
        channel=channel_name,
        author=str(author.get("global_name") or author.get("username") or author_id),
        content=content,
        is_owner=author_id == config.owner_user_id,
        is_bot=bool(author.get("bot")),
        mentions_iris=mentions_iris,
        replies_to_iris=replies_to_iris,
        is_dedicated_channel=channel_id == config.dedicated_channel_id,
    )
    decision = decide_reply(message)
    return GatewayEvent(
        message_id=str(payload.get("id", "")),
        channel_id=channel_id,
        message=message,
        decision=decision,
        immediate=decision.should_reply and decision.priority >= config.immediate_min_priority,
    )


def filter_new_events(
    payloads: Iterable[dict[str, Any]],
    config: GatewayConfig,
    deduplicator: MessageDeduplicator,
) -> list[GatewayEvent]:
    events: list[GatewayEvent] = []
    for payload in payloads:
        event = normalize_message_create(payload, config)
        if event is None or not event.message_id:
            continue
        if deduplicator.accept(event.message_id):
            events.append(event)
    return sorted(events, key=lambda event: (-event.decision.priority, event.message_id))
