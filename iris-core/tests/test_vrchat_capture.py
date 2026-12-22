import json
import tempfile
import unittest
from pathlib import Path

from iris_core.vrchat_capture import (
    CaptureLayout, Frame, MinimapWatcher, Rect, VisionEvent,
    capture_screen_mss, change_event, detect_change, detection_events,
    load_frame_image, ocr_events,
)


def solid(width, height, colour=(0, 0, 0)):
    return Frame(width, height, bytes(colour) * (width * height))


def with_block(frame, rect, colour=(255, 255, 255)):
    rgb = bytearray(frame.rgb)
    for y in range(rect.y, rect.y + rect.height):
        for x in range(rect.x, rect.x + rect.width):
            i = (y * frame.width + x) * 3
            rgb[i:i + 3] = bytes(colour)
    return Frame(frame.width, frame.height, bytes(rgb))


class CropLayoutTest(unittest.TestCase):
    def test_crop_and_ppm(self):
        frame = with_block(solid(100, 80), Rect(10, 10, 20, 20))
        crop = frame.crop(Rect(10, 10, 20, 20))
        self.assertEqual((crop.width, crop.height), (20, 20))
        self.assertEqual(crop.rgb, bytes((255, 255, 255)) * 400)
        self.assertTrue(crop.to_ppm().startswith(b"P6\n20 20\n255\n"))
        with self.assertRaises(ValueError):
            frame.crop(Rect(90, 0, 20, 20))

    def test_default_layout_split(self):
        pet, minimap = CaptureLayout.default().split(solid(1920, 1080))
        self.assertEqual((pet.width, pet.height), (1280, 720))
        self.assertEqual((minimap.width, minimap.height), (640, 640))

    def test_layout_from_json(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "layout.json"
            path.write_text(json.dumps({
                "screen_width": 2560, "screen_height": 1440,
                "pet_view": {"x": 0, "y": 0, "width": 1600, "height": 900},
                "minimap": {"x": 1760, "y": 40, "width": 760, "height": 760},
            }), encoding="utf-8")
            layout = CaptureLayout.from_json(path)
        self.assertEqual(layout.minimap, Rect(1760, 40, 760, 760))
        self.assertEqual(layout.screen_width, 2560)

    def test_example_layout_file(self):
        layout = CaptureLayout.from_json(
            Path(__file__).parent.parent / "capture_layout.example.json")
        self.assertEqual(layout, CaptureLayout.default())


class ChangeDetectionTest(unittest.TestCase):
    def test_detect_change_direction(self):
        before = solid(640, 640)
        after = with_block(before, Rect(480, 480, 80, 80))  # bottom-right
        change = detect_change(before, after)
        self.assertTrue(0 < change.ratio < 0.35)
        self.assertEqual(change.direction_label(), "下右")
        self.assertEqual(detect_change(before, before).ratio, 0.0)

    def test_minimap_watcher_events(self):
        layout = CaptureLayout(pet_view=Rect(0, 0, 64, 64),
                               minimap=Rect(64, 0, 64, 64),
                               screen_width=128, screen_height=64)
        watcher = MinimapWatcher(layout)
        desktop = solid(128, 64)
        self.assertIsNone(watcher.feed(desktop))   # first frame: baseline
        self.assertIsNone(watcher.feed(desktop))   # nothing moved
        moved = with_block(desktop, Rect(110, 40, 12, 12))
        event = watcher.feed(moved)
        self.assertEqual(event["kind"], "something_moved")
        self.assertEqual(event["direction"], "下右")
        flipped = with_block(desktop, Rect(64, 0, 64, 64),
                             colour=(200, 200, 200))
        self.assertEqual(watcher.feed(flipped)["kind"], "scene_changed")


class EventBoundaryTest(unittest.TestCase):
    def test_vision_event_dict_is_jsonable(self):
        event = change_event("minimap",
                             detect_change(solid(64, 64),
                                           with_block(solid(64, 64),
                                                      Rect(48, 48, 12, 12))))
        data = event.to_dict()
        self.assertEqual(data["type"], "vision_event")
        self.assertEqual(data["source"], "minimap")
        self.assertEqual(data["kind"], "something_moved")
        self.assertGreater(data["timestamp"], 0)
        json.dumps(data)  # must not raise


class FrameSourceTest(unittest.TestCase):
    def test_load_ppm_image_file(self):
        frame = with_block(solid(32, 24), Rect(4, 4, 8, 8))
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "desktop.ppm"
            path.write_bytes(frame.to_ppm())
            loaded = load_frame_image(path)
        self.assertEqual(loaded, frame)

    def test_mss_missing_gives_clear_error(self):
        try:
            import mss  # noqa: F401
            self.skipTest("mss installed; real capture needs a desktop")
        except ImportError:
            with self.assertRaises(RuntimeError):
                capture_screen_mss()

    def test_optional_analysers_without_deps(self):
        crop = solid(64, 64)
        self.assertEqual(ocr_events(crop), [])
        self.assertEqual(detection_events(crop), [])


if __name__ == "__main__":
    unittest.main()
