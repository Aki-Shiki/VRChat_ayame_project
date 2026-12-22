import unittest

from iris_core.pet_loop import NotifyMode, Stage
from iris_core.pet_runner import (
    CollectingOutput, PetRunner, vision_event_from_watcher,
)
from iris_core.voice_pipeline import AudioSource, Transcript
from iris_core.vrchat_capture import CaptureLayout, Frame, Rect
from iris_core.vrchat_osc import VRChatOSC, decode_message


def solid(width, height, colour=(0, 0, 0)):
    return Frame(width, height, bytes(colour) * (width * height))


def with_block(frame, rect, colour=(255, 255, 255)):
    rgb = bytearray(frame.rgb)
    for y in range(rect.y, rect.y + rect.height):
        for x in range(rect.x, rect.x + rect.width):
            i = (y * frame.width + x) * 3
            rgb[i:i + 3] = bytes(colour)
    return Frame(frame.width, frame.height, bytes(rgb))


LAYOUT = CaptureLayout(pet_view=Rect(0, 0, 64, 64),
                       minimap=Rect(64, 0, 64, 64),
                       screen_width=128, screen_height=64)


class PetRunnerTest(unittest.TestCase):
    def make_runner(self, **kwargs):
        output = CollectingOutput()
        return PetRunner(output=output, layout=LAYOUT, **kwargs), output

    def test_frame_to_chatbox_end_to_end(self):
        runner, output = self.make_runner()
        desktop = solid(128, 64)
        self.assertIsNone(runner.feed_frame(desktop, now=100.0))  # baseline
        self.assertIsNone(runner.feed_frame(desktop, now=101.0))  # still
        moved = with_block(desktop, Rect(110, 40, 12, 12))  # minimap 右下
        action = runner.feed_frame(moved, now=102.0)
        self.assertIsNotNone(action)
        self.assertIn(action.stage, (Stage.NOTICE, Stage.CAUTION))
        self.assertIn("右下", action.utterance)
        self.assertEqual(output.chatbox_messages,
                         [(action.utterance, action.chatbox_notify)])
        self.assertEqual(len(output.camera_moves), 1)

    def test_scene_changed_frame_is_silent(self):
        runner, output = self.make_runner()
        desktop = solid(128, 64)
        runner.feed_frame(desktop, now=100.0)
        flipped = with_block(desktop, Rect(64, 0, 64, 64),
                             colour=(200, 200, 200))
        self.assertIsNone(runner.feed_frame(flipped, now=101.0))
        self.assertEqual(output.chatbox_messages, [])

    def test_tick_relief_sent_once(self):
        runner, output = self.make_runner()
        desktop = solid(128, 64)
        runner.feed_frame(desktop, now=100.0)
        runner.feed_frame(with_block(desktop, Rect(110, 40, 12, 12)),
                          now=101.0)
        relief = runner.tick(now=120.0)
        self.assertEqual(relief.stage, Stage.RELIEF)
        self.assertIsNone(runner.tick(now=130.0))
        self.assertIn("大丈夫", output.chatbox_messages[-1][0])

    def test_set_mode_off_silences(self):
        runner, output = self.make_runner()
        runner.set_mode(0)
        desktop = solid(128, 64)
        runner.feed_frame(desktop, now=100.0)
        self.assertIsNone(
            runner.feed_frame(with_block(desktop, Rect(110, 40, 12, 12)),
                              now=101.0))
        self.assertEqual(output.chatbox_messages, [])
        runner.set_mode(NotifyMode.NORMAL)
        self.assertEqual(runner.mode, NotifyMode.NORMAL)

    def test_owner_voice_goes_to_same_output(self):
        runner, output = self.make_runner(
            responder=lambda text: f"返事: {text}")
        action = runner.feed_transcript(
            Transcript(AudioSource.OWNER, "アヤメ、聞こえる？", 100.0))
        self.assertIn("返事", action.utterance)
        self.assertEqual(len(output.chatbox_messages), 1)
        self.assertIsNone(runner.feed_transcript(
            Transcript(AudioSource.AMBIENT, "アヤメ、聞こえる？", 101.0)))

    def test_real_osc_packets_from_runner(self):
        sent = []

        class FakeSocket:
            def sendto(self, data, addr):
                sent.append((data, addr))

            def close(self):
                pass

        osc = VRChatOSC(sock=FakeSocket())
        runner = PetRunner(output=osc, layout=LAYOUT)
        desktop = solid(128, 64)
        runner.feed_frame(desktop, now=100.0)
        runner.feed_frame(with_block(desktop, Rect(110, 40, 12, 12)),
                          now=101.0)
        addresses = [decode_message(data)[0] for data, _ in sent]
        self.assertIn("/avatar/parameters/AyameCamYaw", addresses)
        self.assertIn("/chatbox/input", addresses)
        chatbox_args = [decode_message(data)[1] for data, _ in sent
                        if decode_message(data)[0] == "/chatbox/input"]
        self.assertIn("右下", chatbox_args[0][0])

    def test_watcher_dict_conversion(self):
        event = vision_event_from_watcher(
            {"kind": "something_moved", "ratio": 0.01,
             "direction": "右下", "centroid": (0.8, 0.75)}, now=42.0)
        self.assertEqual(event.source, "minimap")
        self.assertEqual(event.timestamp, 42.0)
        self.assertEqual(event.centroid, (0.8, 0.75))


if __name__ == "__main__":
    unittest.main()
