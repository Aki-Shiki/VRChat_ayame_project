"""VRChat OSC pet-gimmick adapter (stdlib only).

Ayame stays on Shiki's avatar as a disclosed AI pet. This module only
speaks VRChat's official OSC surface on localhost:

- send: /chatbox/input (text, send-immediately, notification-sfx)
- send: /chatbox/typing
- send: /avatar/parameters/<name> (pet expression / motion parameters)
- receive: /avatar/parameters/VelocityX|Y|Z, AngularY for dead-reckoning

It never drives /input/* movement: Ayame does not operate Shiki's avatar.
VRChat does not expose absolute world position over OSC, so the minimap
is a relative dead-reckoning trace that drifts and breaks on teleport.
"""
from __future__ import annotations

import math
import socket
import struct
import time
from dataclasses import dataclass, field

CHATBOX_MAX_CHARS = 144
CHATBOX_MAX_LINES = 9
DEFAULT_HOST = "127.0.0.1"
DEFAULT_SEND_PORT = 9000   # app -> VRChat
DEFAULT_RECV_PORT = 9001   # VRChat -> app


def _pad4(data: bytes) -> bytes:
    return data + b"\x00" * ((4 - len(data) % 4) % 4)


def _osc_string(text: str) -> bytes:
    return _pad4(text.encode("utf-8") + b"\x00")


def encode_message(address: str, *args: object) -> bytes:
    """Encode one OSC 1.0 message. Supports str, bool, int, float."""
    if not address.startswith("/"):
        raise ValueError("OSC address must start with /")
    tags = ","
    payload = b""
    for arg in args:
        if isinstance(arg, bool):  # before int: bool is an int subclass
            tags += "T" if arg else "F"
        elif isinstance(arg, str):
            tags += "s"
            payload += _osc_string(arg)
        elif isinstance(arg, int):
            tags += "i"
            payload += struct.pack(">i", arg)
        elif isinstance(arg, float):
            tags += "f"
            payload += struct.pack(">f", arg)
        else:
            raise TypeError(f"unsupported OSC arg type: {type(arg).__name__}")
    return _osc_string(address) + _osc_string(tags) + payload


def decode_message(data: bytes) -> tuple[str, list[object]]:
    """Decode one OSC message (str/bool/int/float args)."""
    def read_string(offset: int) -> tuple[str, int]:
        end = data.index(b"\x00", offset)
        text = data[offset:end].decode("utf-8")
        return text, offset + ((end - offset + 4) // 4) * 4

    address, offset = read_string(0)
    tags, offset = read_string(offset)
    if not tags.startswith(","):
        raise ValueError("missing OSC type tag string")
    args: list[object] = []
    for tag in tags[1:]:
        if tag == "T":
            args.append(True)
        elif tag == "F":
            args.append(False)
        elif tag == "s":
            text, offset = read_string(offset)
            args.append(text)
        elif tag == "i":
            args.append(struct.unpack_from(">i", data, offset)[0])
            offset += 4
        elif tag == "f":
            args.append(struct.unpack_from(">f", data, offset)[0])
            offset += 4
        else:
            raise ValueError(f"unsupported OSC type tag: {tag}")
    return address, args


def split_chatbox(text: str) -> list[str]:
    """Split text into chatbox-sized chunks (144 chars / 9 lines)."""
    chunks: list[str] = []
    rest = text.strip()
    while rest:
        chunk = rest[:CHATBOX_MAX_CHARS]
        if len(rest) > CHATBOX_MAX_CHARS:
            cut = max(chunk.rfind("。"), chunk.rfind("\n"), chunk.rfind(" "))
            if cut > CHATBOX_MAX_CHARS // 2:
                chunk = rest[: cut + 1]
        lines = chunk.split("\n")
        if len(lines) > CHATBOX_MAX_LINES:
            chunk = "\n".join(lines[:CHATBOX_MAX_LINES])
        chunks.append(chunk.strip())
        rest = rest[len(chunk):].strip()
    return [c for c in chunks if c]


class VRChatOSC:
    """Minimal UDP sender for VRChat OSC on localhost."""

    def __init__(self, host: str = DEFAULT_HOST, send_port: int = DEFAULT_SEND_PORT,
                 sock: socket.socket | None = None) -> None:
        self.host = host
        self.send_port = send_port
        self._sock = sock or socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def send(self, address: str, *args: object) -> None:
        self._sock.sendto(encode_message(address, *args), (self.host, self.send_port))

    def chatbox(self, text: str, *, notify: bool = False) -> int:
        """Show text in the chatbox. Returns number of messages sent."""
        chunks = split_chatbox(text)
        for chunk in chunks:
            self.send("/chatbox/input", chunk, True, notify)
        return len(chunks)

    def typing(self, on: bool) -> None:
        self.send("/chatbox/typing", on)

    def avatar_parameter(self, name: str, value: bool | int | float) -> None:
        if not name or "/" in name:
            raise ValueError("parameter name must be a single segment")
        self.send(f"/avatar/parameters/{name}", value)

    # --- dedicated pet camera look direction ---------------------------
    # The avatar carries a Camera on the pet; its yaw/pitch pivot is
    # driven by two local-only float parameters (unsynced, 0 synced
    # bits). Values are normalized to -1..1 for Expression Parameters;
    # the Animator blend tree maps them to degrees (yaw +-180,
    # pitch +-60 by design).
    CAM_YAW_PARAM = "AyameCamYaw"
    CAM_PITCH_PARAM = "AyameCamPitch"
    CAM_YAW_RANGE_DEG = 180.0
    CAM_PITCH_RANGE_DEG = 60.0

    def camera_look(self, yaw_deg: float, pitch_deg: float) -> tuple[float, float]:
        """Point the pet camera. Returns the normalized values sent."""
        yaw = max(-1.0, min(1.0, yaw_deg / self.CAM_YAW_RANGE_DEG))
        pitch = max(-1.0, min(1.0, pitch_deg / self.CAM_PITCH_RANGE_DEG))
        self.avatar_parameter(self.CAM_YAW_PARAM, float(yaw))
        self.avatar_parameter(self.CAM_PITCH_PARAM, float(pitch))
        return yaw, pitch

    def camera_scan(self, steps: int = 8) -> list[tuple[float, float]]:
        """Yaw/pitch pairs for a look-around sweep (behind included)."""
        if steps < 2:
            raise ValueError("steps must be >= 2")
        return [( -180.0 + 360.0 * i / steps, 0.0) for i in range(steps)]

    # --- pet movement modes ---------------------------------------------
    # 0=follow (constraint to avatar anchor), 1=world-fixed (Freeze To
    # World, scout ahead by placing then releasing), 2=return.
    # Synced int (8 bits) so other players see the same mode.
    PET_MODE_PARAM = "AyamePetMode"
    PET_FOLLOW, PET_SCOUT, PET_RETURN = 0, 1, 2

    def pet_mode(self, mode: int) -> None:
        if mode not in (self.PET_FOLLOW, self.PET_SCOUT, self.PET_RETURN):
            raise ValueError(f"unknown pet mode: {mode}")
        self.avatar_parameter(self.PET_MODE_PARAM, int(mode))

    def close(self) -> None:
        self._sock.close()


@dataclass
class DeadReckoningMap:
    """Relative minimap trace from OSC velocity + angular velocity.

    VelocityX/Z are avatar-local (right/forward m/s), AngularY is yaw
    rate. Integrating them gives a path relative to the start point.
    It drifts over time and is invalid after teleport/respawn/world
    change, so callers must reset() then and label it as approximate.
    """

    x: float = 0.0
    z: float = 0.0
    yaw_deg: float = 0.0
    vx: float = 0.0
    vz: float = 0.0
    angular_y: float = 0.0
    trail: list[tuple[float, float]] = field(default_factory=list)
    _last: float | None = None

    def reset(self) -> None:
        self.x = self.z = self.yaw_deg = 0.0
        self.trail = [(0.0, 0.0)]
        self._last = None

    def update_parameter(self, name: str, value: float, now: float | None = None) -> None:
        now = time.monotonic() if now is None else now
        if self._last is not None:
            dt = min(now - self._last, 1.0)  # clamp gaps (menu, loading)
            self.yaw_deg = (self.yaw_deg + self.angular_y * dt) % 360.0
            yaw = math.radians(self.yaw_deg)
            # local right/forward -> map east/north
            self.x += (self.vx * math.cos(yaw) + self.vz * math.sin(yaw)) * dt
            self.z += (-self.vx * math.sin(yaw) + self.vz * math.cos(yaw)) * dt
            if not self.trail or math.hypot(self.x - self.trail[-1][0],
                                            self.z - self.trail[-1][1]) > 0.5:
                self.trail.append((self.x, self.z))
        self._last = now
        if name == "VelocityX":
            self.vx = value
        elif name == "VelocityZ":
            self.vz = value
        elif name == "AngularY":
            self.angular_y = value

    def heading_label(self) -> str:
        labels = ["北", "北東", "東", "南東", "南", "南西", "西", "北西"]
        return labels[int((self.yaw_deg + 22.5) // 45) % 8]
