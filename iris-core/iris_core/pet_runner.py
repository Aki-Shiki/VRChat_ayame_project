"""VRChatペット「アヤメ」の常駐ループ配線（画面→判定→OSC）。

pet_loop.PetLoop は判定だけ、vrchat_capture.MinimapWatcher は
変化検出だけ、vrchat_osc.VRChatOSC は送信だけを担当していた。
ここはその3つを実際に一続きにする層:

  デスクトップ画面 Frame
    -> MinimapWatcher.feed()        （ミニマップの変化を dict で返す）
    -> VisionEvent へ変換
    -> PetLoop.feed_vision()        （通知段階の判定）
    -> dispatch(action, output)     （OSC chatbox / カメラ向き）

あわせて tick() で「安心」を一度だけ出し、feed_transcript() で
四季の声への返事も同じ出力先へ流す。

出力先は注入式（PetOutput）。実機では VRChatOSC、テストでは偽の
出力先、確認用には CollectingOutput を使う。画面取得そのもの
（mss 等）と STT/TTS の実接続はここでは行わない。呼び出し側が
Frame と Transcript を渡す。
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field

from .pet_loop import NotifyMode, PetAction, PetLoop, PetOutput, dispatch
from .voice_pipeline import Transcript
from .vrchat_capture import CaptureLayout, Frame, MinimapWatcher, VisionEvent


def vision_event_from_watcher(data: dict, *, source: str = "minimap",
                              now: float | None = None) -> VisionEvent:
    """MinimapWatcher.feed() の dict を VisionEvent へ変換する。"""
    centroid = data.get("centroid", (0.5, 0.5))
    return VisionEvent(
        source=source,
        kind=str(data["kind"]),
        ratio=float(data.get("ratio", 0.0)),
        direction=str(data.get("direction", "中央")),
        centroid=(float(centroid[0]), float(centroid[1])),
        detail=str(data.get("detail", "")),
        timestamp=time.time() if now is None else now,
    )


@dataclass
class CollectingOutput:
    """送信せずに記録だけする出力先（確認・デモ用）。"""

    chatbox_messages: list[tuple[str, bool]] = field(default_factory=list)
    camera_moves: list[tuple[float, float]] = field(default_factory=list)

    def chatbox(self, text: str, *, notify: bool = False) -> None:
        self.chatbox_messages.append((text, notify))

    def camera_look(self, yaw_deg: float, pitch_deg: float) -> None:
        self.camera_moves.append((yaw_deg, pitch_deg))


@dataclass
class PetRunner:
    """画面フレームと音声を受け取り、判定して出力先へ流す常駐部品。

    output: 実機では VRChatOSC（chatbox / camera_look を持つ）。
    responder: 四季に呼びかけられた時の返答生成（AyameAgent.chat 等）。
    """

    output: PetOutput
    layout: CaptureLayout | None = None
    mode: NotifyMode = NotifyMode.NORMAL
    responder: object | None = None
    _watcher: MinimapWatcher = field(init=False, repr=False)
    _loop: PetLoop = field(init=False, repr=False)

    def __post_init__(self) -> None:
        self._watcher = MinimapWatcher(self.layout)
        self._loop = PetLoop(mode=self.mode, responder=self.responder)

    def set_mode(self, mode: NotifyMode | int) -> None:
        """AyameNotifyMode（0..3）の変更を判定器へ反映する。"""
        self.mode = NotifyMode(mode)
        self._loop.mode = self.mode

    def feed_frame(self, desktop: Frame,
                   *, now: float | None = None) -> PetAction | None:
        """デスクトップ画面1枚を処理し、行動があれば送信して返す。"""
        data = self._watcher.feed(desktop)
        if data is None:
            return None
        event = vision_event_from_watcher(data, now=now)
        action = self._loop.feed_vision(event, now=now)
        if action is not None:
            dispatch(action, self.output)
        return action

    def feed_event(self, event: VisionEvent,
                   *, now: float | None = None) -> PetAction | None:
        """OCR / 物体検出などの VisionEvent を直接処理する。"""
        action = self._loop.feed_vision(event, now=now)
        if action is not None:
            dispatch(action, self.output)
        return action

    def feed_transcript(self, transcript: Transcript) -> PetAction | None:
        """四季の声への返事を同じ出力先へ流す（周りの声には返さない）。"""
        action = self._loop.feed_transcript(transcript)
        if action is not None:
            dispatch(action, self.output)
        return action

    def tick(self, *, now: float | None = None) -> PetAction | None:
        """定期呼び出し。動きが止んでいたら一度だけ「安心」を送る。"""
        action = self._loop.tick(now=now)
        if action is not None:
            dispatch(action, self.output)
        return action
