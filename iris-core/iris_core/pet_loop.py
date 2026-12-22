"""VRChatペット「アヤメ」のイベント配線試作。

これまで別々にあった部品をつなぐ層:
  vrchat_capture.VisionEvent（ミニマップ／ペット視界の変化）
  voice_pipeline.Transcript（四季の声・周りの声）
      -> 通知段階の判定（気づき／注意／警告／安心、ねいろ設計）
      -> 発話テキスト＋カメラ向き指示（PetAction）
      -> 出力先（OSC chatbox 等、注入式）

正直さの約束（ねいろの通知設計より）:
- 変化率 ratio は確信度ではない。ratio だけで「何かいる」と断定しないし、
  ratio だけで警告段階にも上げない。警告は detail（物体検出ラベル等）が
  ある時だけ。
- scene_changed（四季自身の移動で画面が大きく変わった）は通知しない。
- クールダウン中は同じ段階を繰り返さない。動きが止んだら一度だけ「安心」。
- AyameNotifyMode: 0=off / 1=quiet（注意以上のみ）/ 2=normal / 3=watch
  （気づきの閾値を下げる）。アバター側パラメーターと対応させる想定。

実機（VRChat表示・OSC受信・STT/TTS接続）は未確認。ここは判定と配線の試作で、
出力先は Protocol 注入なので、テストでは偽の出力先で検証する。
"""
from __future__ import annotations

import time
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Callable, Protocol

from .voice_pipeline import AudioSource, Transcript, is_addressed_to_ayame
from .vrchat_capture import VisionEvent


class NotifyMode(IntEnum):
    OFF = 0
    QUIET = 1
    NORMAL = 2
    WATCH = 3


class Stage(IntEnum):
    NONE = 0
    NOTICE = 1    # 気づき
    CAUTION = 2   # 注意
    WARNING = 3   # 警告（detail がある時だけ）
    RELIEF = 4    # 安心（動きが止んだ）


@dataclass(frozen=True)
class PetAction:
    stage: Stage
    utterance: str
    chatbox_notify: bool = False
    camera_yaw_deg: float | None = None  # ペットカメラを向ける向きの提案


class PetOutput(Protocol):
    def chatbox(self, text: str, *, notify: bool = False) -> None: ...
    def camera_look(self, yaw_deg: float, pitch_deg: float) -> None: ...


@dataclass
class PetLoop:
    """VisionEvent と Transcript を受け取り、PetAction を返す判定器。

    responder: 四季に呼びかけられた時の返答生成（AyameAgent.chat 等）。
    未注入なら定型の相づちだけ返す（LLM未接続を装わない）。
    """

    mode: NotifyMode = NotifyMode.NORMAL
    cooldown_sec: float = 20.0
    relief_after_sec: float = 8.0
    responder: Callable[[str], str] | None = None
    _last_action_at: float = field(default=-1e18, repr=False)
    _last_stage: Stage = field(default=Stage.NONE, repr=False)
    _movement_since: float | None = field(default=None, repr=False)
    _announced_movement: bool = field(default=False, repr=False)

    # 気づきの最小変化率。watch では敏感に、quiet では気づき自体を出さない。
    def _notice_ratio(self) -> float:
        return 0.001 if self.mode is NotifyMode.WATCH else 0.004

    def feed_vision(self, event: VisionEvent,
                    *, now: float | None = None) -> PetAction | None:
        now = time.time() if now is None else now
        if self.mode is NotifyMode.OFF:
            return None
        if event.kind == "scene_changed":
            # 四季が動いただけの可能性が高い。通知せず、安心判定もリセット。
            self._movement_since = None
            self._announced_movement = False
            return None
        if event.kind not in ("something_moved", "object_found", "text_found"):
            return None

        stage = self._stage_for(event, now)
        if stage is Stage.NONE:
            return None
        if self.mode is NotifyMode.QUIET and stage < Stage.CAUTION:
            return None
        if (now - self._last_action_at < self.cooldown_sec
                and stage <= self._last_stage):
            return None  # 同じ段階の繰り返しはクールダウンで抑える

        self._last_action_at = now
        self._last_stage = stage
        self._announced_movement = True
        return PetAction(
            stage=stage,
            utterance=self._utterance(event, stage),
            chatbox_notify=stage >= Stage.CAUTION,
            camera_yaw_deg=self._yaw_for(event),
        )

    def _stage_for(self, event: VisionEvent, now: float) -> Stage:
        if event.detail and event.kind == "object_found":
            return Stage.WARNING
        if event.ratio < self._notice_ratio():
            return Stage.NONE
        if self._movement_since is None:
            self._movement_since = now
        sustained = now - self._movement_since
        # 大きめの変化、または続いている動きは「注意」。ただし断定はしない。
        if event.ratio >= 0.05 or sustained >= 5.0:
            return Stage.CAUTION
        return Stage.NOTICE

    def tick(self, *, now: float | None = None) -> PetAction | None:
        """定期呼び出し用。知らせた動きが止んでいたら一度だけ「安心」。"""
        now = time.time() if now is None else now
        if (self._announced_movement and self._movement_since is not None
                and now - self._last_action_at >= self.relief_after_sec):
            self._announced_movement = False
            self._movement_since = None
            self._last_stage = Stage.NONE
            return PetAction(stage=Stage.RELIEF,
                             utterance="もう動いてないみたい。大丈夫そうだよ。")
        return None

    def feed_transcript(self, transcript: Transcript) -> PetAction | None:
        """四季の声を優先。周りの声（ambient）には自分から返事しない。"""
        if transcript.source is not AudioSource.OWNER:
            return None
        if not is_addressed_to_ayame(transcript.text):
            return None
        if self.responder is None:
            text = "うん、聞いてるよ、四季。（頭脳への配線はまだ試作中だよ）"
        else:
            text = self.responder(transcript.text)
        return PetAction(stage=Stage.NOTICE, utterance=text)

    @staticmethod
    def _yaw_for(event: VisionEvent) -> float:
        # 画面内の横位置を ±60 度のカメラ向き提案に変換するだけ。
        # 前後左右への変換はミニマップの向き設定（四季側）次第なので行わない。
        return round((event.centroid[0] - 0.5) * 120.0, 1)

    @staticmethod
    def _utterance(event: VisionEvent, stage: Stage) -> str:
        where = "" if event.direction == "中央" else f"{event.direction}の方で"
        if stage is Stage.WARNING:
            return f"四季、{where}{event.detail}が見えたよ。気をつけて！"
        if stage is Stage.CAUTION:
            return f"四季、{where}何か動いてるかも。ちょっと見てみて。"
        return f"ん？{where}何か動いた気がする。"


def dispatch(action: PetAction, output: PetOutput) -> None:
    """PetAction を出力先（OSC等）へ流す。カメラ指示があれば先に向ける。"""
    if action.camera_yaw_deg is not None:
        output.camera_look(action.camera_yaw_deg, 0.0)
    output.chatbox(action.utterance, notify=action.chatbox_notify)
