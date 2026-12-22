import tempfile
import unittest
from pathlib import Path

from iris_core.agent import AyameAgent
from iris_core.config import IrisConfig
from iris_core.memory import MemoryStore


class FakeLLM:
    def __init__(self) -> None:
        self.last_system_prompt = ""
        self.last_user_text = ""
        self.last_history = None

    def chat(self, user_text: str, system_prompt: str | None = None, history=None) -> str:
        self.last_user_text = user_text
        self.last_system_prompt = system_prompt or ""
        self.last_history = history
        return "うん、わかったよ。"


class AgentTest(unittest.TestCase):
    def setUp(self) -> None:
        self.tmp = tempfile.TemporaryDirectory()
        self.memory = MemoryStore(Path(self.tmp.name) / "test.sqlite3")
        self.memory.remember(
            "relationship",
            "名前はアヤメ",
            "私の名前はアヤメ。四季が名付けてくれた。",
            importance=5,
            tags=["名前"],
        )
        self.llm = FakeLLM()
        self.agent = AyameAgent(IrisConfig(), self.memory, self.llm)  # type: ignore[arg-type]

    def tearDown(self) -> None:
        self.tmp.cleanup()

    def test_memory_is_injected_into_system_prompt(self) -> None:
        reply = self.agent.chat("あなたの名前は？")
        self.assertEqual(reply, "うん、わかったよ。")
        self.assertIn("アヤメ", self.llm.last_system_prompt)
        self.assertIn("四季が名付けてくれた", self.llm.last_system_prompt)
        # Both sides of the turn are in the raw event log.
        self.assertEqual(self.memory.count_events(), 2)

    def test_history_is_passed_through(self) -> None:
        history = [{"role": "user", "content": "さっきの話"},
                   {"role": "assistant", "content": "うん"}]
        self.agent.chat("続きだけど", history=history)
        self.assertEqual(self.llm.last_history, history)

    def test_approval_actions_are_not_sent_to_llm(self) -> None:
        for text in ("そのファイルを削除して", "これを送信して", "これを購入して"):
            reply = self.agent.chat(text)
            self.assertIn("承認", reply)
        self.assertEqual(self.llm.last_user_text, "")  # LLM never called

    def test_safety_defaults_are_on(self) -> None:
        config = IrisConfig()
        self.assertTrue(config.require_approval_for_delete)
        self.assertTrue(config.require_approval_for_external_send)
        self.assertTrue(config.require_approval_for_purchase)
        self.assertFalse(config.allow_public_server_bots)
        self.assertFalse(config.allow_steam_account_automation)

    def test_unconnected_bodies_refuse_honestly(self) -> None:
        for tool in ("minecraft", "discord", "operator-pc"):
            result = self.agent.call_tool(tool, "石を集めて")
            self.assertFalse(result.ok)
            self.assertIn("未接続", result.detail)
        self.assertFalse(self.agent.call_tool("unknown", "x").ok)


if __name__ == "__main__":
    unittest.main()
