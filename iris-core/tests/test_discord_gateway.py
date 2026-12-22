import unittest

from iris_core.discord_gateway import (
    GatewayConfig,
    MessageDeduplicator,
    filter_new_events,
    normalize_message_create,
)


CONFIG = GatewayConfig(
    bot_user_id="1390148068216803459",
    owner_user_id="456685336446238741",
    guild_id="971661272766627860",
    channel_names={
        "1016295441144488018": "雑談",
        "1582536350966751262": "🍵茶所",
    },
    dedicated_channel_id="1582536350966751262",
)


def payload(**overrides):
    data = {
        "id": "1001",
        "guild_id": CONFIG.guild_id,
        "channel_id": "1016295441144488018",
        "content": "こんにちは",
        "author": {"id": "999", "username": "someone", "bot": False},
        "mentions": [],
    }
    data.update(overrides)
    return data


class DiscordGatewayTest(unittest.TestCase):
    def test_mention_is_immediate(self):
        event = normalize_message_create(
            payload(content="<@1390148068216803459> よろしくね"),
            CONFIG,
        )
        self.assertIsNotNone(event)
        self.assertTrue(event.decision.should_reply)
        self.assertTrue(event.immediate)
        self.assertEqual(event.decision.priority, 100)

    def test_reply_to_iris_is_immediate(self):
        event = normalize_message_create(
            payload(
                content="ありがとう",
                referenced_message={"author": {"id": CONFIG.bot_user_id}},
            ),
            CONFIG,
        )
        self.assertTrue(event.immediate)

    def test_owner_in_dedicated_channel_is_immediate(self):
        event = normalize_message_create(
            payload(
                channel_id=CONFIG.dedicated_channel_id,
                content="今日は何をしようか",
                author={"id": CONFIG.owner_user_id, "username": "shiki", "bot": False},
            ),
            CONFIG,
        )
        self.assertTrue(event.immediate)
        self.assertEqual(event.decision.priority, 90)

    def test_other_bot_mention_is_ignored(self):
        event = normalize_message_create(
            payload(
                content="<@1390148068216803459>",
                author={"id": "888", "username": "other-bot", "bot": True},
            ),
            CONFIG,
        )
        self.assertFalse(event.decision.should_reply)

    def test_out_of_scope_channel_is_ignored(self):
        event = normalize_message_create(payload(channel_id="123"), CONFIG)
        self.assertIsNone(event)

    def test_deduplication(self):
        dedup = MessageDeduplicator()
        first = filter_new_events([payload()], CONFIG, dedup)
        second = filter_new_events([payload()], CONFIG, dedup)
        self.assertEqual(len(first), 1)
        self.assertEqual(second, [])


if __name__ == "__main__":
    unittest.main()
