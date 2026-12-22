"""Desktop capture regions for Ayame's VRChat pet view + minimap.

Shiki's avatar shows two feeds on the desktop screen (Shiki is in VR,
so the desktop display is free): the pet's dedicated camera view and
Shiki's overhead-camera minimap. This module is the ocha-side half:
given a captured frame it crops the two regions and detects change,
so Ayame can notice "something moved on the minimap" and then look
with the pet camera. Frames are not stored; only change summaries
leave this module.

Stdlib only and capture-source agnostic: the Windows side feeds raw
RGB bytes (e.g. from mss/PIL later); tests feed synthetic frames.
Region rectangles come from a layout config so Shiki can move/resize
the feeds in Unity and only the JSON needs to change.
"""
from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class Rect:
    x: int
    y: int
    width: int
    height: int

    def __post_init__(self) -> None:
        if self.x < 0 or self.y < 0 or self.width <= 0 or self.height <= 0:
            raise ValueError(f"invalid rect: {self}")

    @classmethod
    def from_dict(cls, data: dict) -> "Rect":
        return cls(int(data["x"]), int(data["y"]),
                   int(data["width"]), int(data["height"]))


@dataclass(frozen=True)
class Frame:
    """One captured desktop frame, packed RGB, row-major."""

    width: int
    height: int
    rgb: bytes

    def __post_init__(self) -> None:
        if len(self.rgb) != self.width * self.height * 3:
            raise ValueError("rgb length does not match width*height*3")

    def crop(self, rect: Rect) -> "Frame":
        if rect.x + rect.width > self.width or rect.y + rect.height > self.height:
            raise ValueError(f"rect {rect} outside frame {self.width}x{self.height}")
        rows = []
        stride = self.width * 3
        for row in range(rect.y, rect.y + rect.height):
            start = row * stride + rect.x * 3
            rows.append(self.rgb[start:start + rect.width * 3])
        return Frame(rect.width, rect.height, b"".join(rows))

    def to_ppm(self) -> bytes:
        """Binary PPM, for handing a crop to OCR/detection or debugging."""
        return f"P6\n{self.width} {self.height}\n255\n".encode() + self.rgb


@dataclass(frozen=True)
class CaptureLayout:
    """Where the two feeds sit on the desktop screen."""

    pet_view: Rect
    minimap: Rect
    screen_width: int = 1920
    screen_height: int = 1080

    @classmethod
    def default(cls) -> "CaptureLayout":
        # Matches PET_AYAME.md: pet view left 1280x720,
        # minimap top-right 640x640 on a 1920x1080 desktop.
        return cls(pet_view=Rect(0, 0, 1280, 720),
                   minimap=Rect(1280, 0, 640, 640))

    @classmethod
    def from_json(cls, path: str | Path) -> "CaptureLayout":
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        return cls(pet_view=Rect.from_dict(data["pet_view"]),
                   minimap=Rect.from_dict(data["minimap"]),
                   screen_width=int(data.get("screen_width", 1920)),
                   screen_height=int(data.get("screen_height", 1080)))

    def split(self, frame: Frame) -> tuple[Frame, Frame]:
        """Return (pet_view, minimap) crops of a desktop frame."""
        return frame.crop(self.pet_view), frame.crop(self.minimap)


@dataclass(frozen=True)
class Change:
    """Summary of what changed between two same-sized crops."""

    ratio: float            # fraction of sampled pixels that changed
    centroid_x: float       # 0..1 across the crop, 0.5 = centre
    centroid_y: float       # 0..1 down the crop, 0.5 = centre

    def direction_label(self) -> str:
        """Screen-space direction of the change, e.g. 右下 / 中央.

        This is minimap-screen direction only. Turning it into
        前後左右 relative to Shiki needs the minimap's orientation
        (north-up vs heading-up), which Shiki's setup decides.
        """
        dx = self.centroid_x - 0.5
        dy = self.centroid_y - 0.5
        if abs(dx) < 0.15 and abs(dy) < 0.15:
            return "中央"
        vertical = "上" if dy < -0.15 else "下" if dy > 0.15 else ""
        horizontal = "左" if dx < -0.15 else "右" if dx > 0.15 else ""
        return vertical + horizontal or "中央"


def detect_change(before: Frame, after: Frame, *,
                  pixel_threshold: int = 32, step: int = 4) -> Change:
    """Compare two crops on a sampled grid (every `step` pixels)."""
    if (before.width, before.height) != (after.width, after.height):
        raise ValueError("frames must be the same size")
    changed = sampled = 0
    sum_x = sum_y = 0.0
    for y in range(0, before.height, step):
        row = y * before.width * 3
        for x in range(0, before.width, step):
            i = row + x * 3
            sampled += 1
            if max(abs(before.rgb[i + c] - after.rgb[i + c])
                   for c in range(3)) > pixel_threshold:
                changed += 1
                sum_x += x / max(before.width - 1, 1)
                sum_y += y / max(before.height - 1, 1)
    if changed == 0:
        return Change(0.0, 0.5, 0.5)
    return Change(changed / sampled, sum_x / changed, sum_y / changed)


class MinimapWatcher:
    """Feed desktop frames; get an event when the minimap moves.

    The whole minimap shifts as Shiki walks, so callers should treat
    a large ratio as "Shiki moved / scene changed" and a small,
    localised change while standing still as "something nearby
    moved" — the cue for Ayame to turn the pet camera and look.
    """

    def __init__(self, layout: CaptureLayout | None = None, *,
                 min_ratio: float = 0.002, max_ratio: float = 0.35) -> None:
        self.layout = layout or CaptureLayout.default()
        self.min_ratio = min_ratio
        self.max_ratio = max_ratio
        self._previous_minimap: Frame | None = None

    def feed(self, desktop: Frame) -> dict | None:
        _, minimap = self.layout.split(desktop)
        previous, self._previous_minimap = self._previous_minimap, minimap
        if previous is None:
            return None
        change = detect_change(previous, minimap)
        if change.ratio < self.min_ratio:
            return None
        kind = "scene_changed" if change.ratio > self.max_ratio else "something_moved"
        return {"kind": kind, "ratio": round(change.ratio, 4),
                "direction": change.direction_label(),
                "centroid": (round(change.centroid_x, 3),
                             round(change.centroid_y, 3))}


# --- event boundary to Ayame core ---------------------------------------
# The capture app never sends images to the core by default. It sends
# small JSON-able events; the core (text LLM) decides what to say/do,
# e.g. turn the pet camera toward `direction` and look again.
#
# {
#   "type": "vision_event", "source": "minimap" | "pet_view",
#   "kind": "something_moved" | "scene_changed" | "text_found"
#           | "object_found",
#   "ratio": 0.01, "direction": "下右", "centroid": [0.8, 0.75],
#   "detail": "optional OCR text / detection label",
#   "timestamp": 1734750000.0
# }

import time as _time
from dataclasses import asdict as _asdict


@dataclass(frozen=True)
class VisionEvent:
    source: str
    kind: str
    ratio: float = 0.0
    direction: str = "中央"
    centroid: tuple[float, float] = (0.5, 0.5)
    detail: str = ""
    timestamp: float = 0.0

    def to_dict(self) -> dict:
        data = _asdict(self)
        data["type"] = "vision_event"
        data["centroid"] = list(self.centroid)
        if not data["timestamp"]:
            data["timestamp"] = _time.time()
        return data


def change_event(source: str, change: Change, *,
                 max_ratio: float = 0.35) -> VisionEvent:
    kind = "scene_changed" if change.ratio > max_ratio else "something_moved"
    return VisionEvent(source=source, kind=kind,
                       ratio=round(change.ratio, 4),
                       direction=change.direction_label(),
                       centroid=(round(change.centroid_x, 3),
                                 round(change.centroid_y, 3)))


# --- frame sources (all optional dependencies, lazy) --------------------

def load_frame_image(path: str | Path) -> Frame:
    """Load a desktop screenshot from a file (for tests / debugging).

    PPM (P6) is stdlib-only. PNG/JPEG need Pillow, imported lazily so
    the core runs without it.
    """
    path = Path(path)
    if path.suffix.lower() == ".ppm":
        data = path.read_bytes()
        header, _, pixels = data.partition(b"255\n")
        parts = header.split()
        if len(parts) != 3 or parts[0] != b"P6":
            raise ValueError(f"unsupported PPM header in {path}")
        return Frame(int(parts[1]), int(parts[2]), pixels)
    try:
        from PIL import Image
    except ImportError as exc:
        raise RuntimeError(
            "Pillow is needed for PNG/JPEG input; PPM works without it"
        ) from exc
    with Image.open(path) as image:
        rgb = image.convert("RGB")
        return Frame(rgb.width, rgb.height, rgb.tobytes())


def capture_screen_mss(monitor: int = 1) -> Frame:
    """Grab the desktop on Windows via mss (optional dependency).

    Not exercised on the dev VM (no Windows / no desktop); the layout
    crop + change detection it feeds are tested with image files.
    """
    try:
        import mss
    except ImportError as exc:
        raise RuntimeError(
            "mss is not installed; on the Windows PC: pip install mss"
        ) from exc
    with mss.mss() as sct:
        shot = sct.grab(sct.monitors[monitor])
        # mss gives BGRA; convert to packed RGB.
        bgra = shot.bgra
        rgb = bytearray(len(bgra) // 4 * 3)
        rgb[0::3] = bgra[2::4]
        rgb[1::3] = bgra[1::4]
        rgb[2::3] = bgra[0::4]
        return Frame(shot.width, shot.height, bytes(rgb))


# --- optional analysers: OCR / object detection -------------------------
# Each returns VisionEvents, or [] when its dependency is missing, so
# the capture loop always runs. Real engines are chosen on the AI PC
# (CPU OCR/detection per PET_AYAME.md); these are the seams.

def ocr_events(crop: Frame, source: str = "pet_view") -> list[VisionEvent]:
    try:
        import io

        import pytesseract
        from PIL import Image
    except ImportError:
        return []
    text = pytesseract.image_to_string(
        Image.open(io.BytesIO(crop.to_ppm())), lang="jpn+eng").strip()
    if not text:
        return []
    return [VisionEvent(source=source, kind="text_found", detail=text)]


def detection_events(crop: Frame, source: str = "pet_view",
                     model_path: str | None = None) -> list[VisionEvent]:
    try:
        from ultralytics import YOLO
    except ImportError:
        return []
    if not model_path:
        return []
    import io

    from PIL import Image
    results = YOLO(model_path)(Image.open(io.BytesIO(crop.to_ppm())),
                               verbose=False)
    events = []
    for result in results:
        for box in result.boxes:
            label = result.names[int(box.cls[0])]
            x0, y0, x1, y1 = (float(v) for v in box.xyxy[0])
            cx = (x0 + x1) / 2 / crop.width
            cy = (y0 + y1) / 2 / crop.height
            events.append(VisionEvent(
                source=source, kind="object_found", detail=label,
                direction=Change(0.0, cx, cy).direction_label(),
                centroid=(round(cx, 3), round(cy, 3))))
    return events
