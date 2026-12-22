import tempfile
import unittest
from pathlib import Path

from iris_core.memory import MemoryStore


class MemoryStoreTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.store = MemoryStore(Path(self.tmp.name) / "test.sqlite3")

    def tearDown(self):
        self.tmp.cleanup()

    def test_remember_and_recall_by_keyword_and_importance(self):
        self.store.remember("episode", "初めてのマイクラ", "一緒に石を掘った",
                            why_it_matters="相棒としての最初の思い出", importance=5,
                            tags=["minecraft"])
        self.store.remember("preference", "飲み物", "お茶が好き", importance=2)
        hits = self.store.recall("マイクラ")
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0]["why_it_matters"], "相棒としての最初の思い出")
        self.assertEqual(hits[0]["tags"], ["minecraft"])
        # No query: most important first.
        self.assertEqual(self.store.recall()[0]["title"], "初めてのマイクラ")

    def test_supersede_and_forget_hide_from_recall(self):
        old = self.store.remember("fact", "住まい", "旧情報")
        self.store.remember("fact", "住まい", "新情報", supersedes_id=old)
        self.assertEqual([m["summary"] for m in self.store.recall("住まい")], ["新情報"])
        gone = self.store.remember("fact", "消すもの", "秘密")
        self.assertTrue(self.store.forget(gone))
        self.assertEqual(self.store.recall("消すもの"), [])
        self.assertEqual(self.store.count_memories(), 1)

    def test_validation_and_clamping(self):
        with self.assertRaises(ValueError):
            self.store.remember("diary", "x", "y")
        mid = self.store.remember("decision", "方針", "決めた", importance=99, confidence=2)
        row = self.store.recall("方針")[0]
        self.assertEqual((row["id"], row["importance"], row["confidence"]), (mid, 5, 1.0))

    def test_event_log_still_works(self):
        self.store.add_event("cli", "四季", "message", "おはよう")
        self.assertEqual(self.store.count_events(), 1)
        self.assertEqual(self.store.recent_events()[0]["content"], "おはよう")


if __name__ == "__main__":
    unittest.main()
