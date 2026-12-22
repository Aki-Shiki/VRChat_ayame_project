import unittest

from iris_core.pet_loop import NotifyMode, PetLoop, Stage, dispatch
from iris_core.voice_pipeline import AudioSource, Transcript
from iris_core.vrchat_capture import VisionEvent


def moved(ratio=0.01, direction="右下", centroid=(0.8, 0.75)):
    return VisionEvent(source="minimap", kind="something_moved",
                       ratio=ratio, direction=direction, centroid=centroid)


class PetLoopTest(unittest.TestCase):
    def test_small_movement_is_notice_without_assertion(self):
        action = PetLoop().feed_vision(moved(), now=100.0)
        self.assertEqual(action.stage, Stage.NOTICE)
        self.assertIn("気がする", action.utterance)
        self.assertFalse(action.chatbox_notify)
        self.assertAlmostEqual(action.camera_yaw_deg, 36.0)

    def test_scene_changed_is_silent(self):
        event = VisionEvent(source="minimap", kind="scene_changed", ratio=0.6)
        self.assertIsNone(PetLoop().feed_vision(event, now=100.0))

    def test_ratio_alone_never_warns(self):
        action = PetLoop().feed_vision(moved(ratio=0.3), now=100.0)
        self.assertEqual(action.stage, Stage.CAUTION)

    def test_object_detail_warns(self):
        event = VisionEvent(source="pet_view", kind="object_found",
                            ratio=0.02, direction="左", detail="人影")
        action = PetLoop().feed_vision(event, now=100.0)
        self.assertEqual(action.stage, Stage.WARNING)
        self.assertTrue(action.chatbox_notify)

    def test_cooldown_suppresses_repeat_but_not_escalation(self):
        loop = PetLoop(cooldown_sec=20.0)
        self.assertIsNotNone(loop.feed_vision(moved(), now=100.0))
        self.assertIsNone(loop.feed_vision(moved(), now=103.0))
        escalated = loop.feed_vision(moved(ratio=0.2), now=104.0)
        self.assertEqual(escalated.stage, Stage.CAUTION)

    def test_quiet_mode_skips_notice_and_off_skips_all(self):
        self.assertIsNone(
            PetLoop(mode=NotifyMode.QUIET).feed_vision(moved(), now=100.0))
        self.assertIsNone(
            PetLoop(mode=NotifyMode.OFF).feed_vision(moved(ratio=0.3), now=100.0))

    def test_relief_once_after_movement_stops(self):
        loop = PetLoop(relief_after_sec=8.0)
        loop.feed_vision(moved(), now=100.0)
        self.assertIsNone(loop.tick(now=105.0))
        relief = loop.tick(now=109.0)
        self.assertEqual(relief.stage, Stage.RELIEF)
        self.assertIsNone(loop.tick(now=120.0))

    def test_owner_voice_answered_ambient_ignored(self):
        loop = PetLoop(responder=lambda text: f"返事: {text}")
        owner = Transcript(AudioSource.OWNER, "アヤメ、聞こえる？", 100.0)
        ambient = Transcript(AudioSource.AMBIENT, "アヤメ、聞こえる？", 100.0)
        self.assertIn("返事", loop.feed_transcript(owner).utterance)
        self.assertIsNone(loop.feed_transcript(ambient))

    def test_dispatch_sends_camera_then_chatbox(self):
        calls = []

        class FakeOutput:
            def chatbox(self, text, *, notify=False):
                calls.append(("chatbox", text, notify))

            def camera_look(self, yaw, pitch):
                calls.append(("camera", yaw, pitch))

        action = PetLoop().feed_vision(moved(), now=100.0)
        dispatch(action, FakeOutput())
        self.assertEqual(calls[0][0], "camera")
        self.assertEqual(calls[1][0], "chatbox")


if __name__ == "__main__":
    unittest.main()
