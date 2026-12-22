import unittest

from iris_core.policy import IncomingMessage, decide_reply


class PolicyTest(unittest.TestCase):
    def test_mention_gets_reply(self):
        message = IncomingMessage("discord", "雑談", "四季", "@イリス", True, False, True)
        self.assertTrue(decide_reply(message).should_reply)

    def test_other_bot_is_ignored(self):
        message = IncomingMessage("discord", "雑談", "Bot", "@イリス", False, True, True)
        self.assertFalse(decide_reply(message).should_reply)

    def test_owner_in_dedicated_channel_gets_reply(self):
        message = IncomingMessage("discord", "🍵茶所", "四季", "今日は何をしようか", True, False, False, False, True)
        self.assertTrue(decide_reply(message).should_reply)


if __name__ == "__main__":
    unittest.main()
