from __future__ import annotations

import math
import struct
from dataclasses import dataclass, field
from enum import Enum


class VoiceCommand(Enum):
    JOIN = "join"
    LEAVE = "leave"
    MUTE = "mute"
    UNMUTE = "unmute"
    LISTEN_OFF = "listen_off"
    LISTEN_ON = "listen_on"
    STOP = "stop"


_COMMAND_ALIASES = {
    "join": VoiceCommand.JOIN,
    "入って": VoiceCommand.JOIN,
    "参加": VoiceCommand.JOIN,
    "leave": VoiceCommand.LEAVE,
    "出て": VoiceCommand.LEAVE,
    "退出": VoiceCommand.LEAVE,
    "mute": VoiceCommand.MUTE,
    "黙って": VoiceCommand.MUTE,
    "unmute": VoiceCommand.UNMUTE,
    "喋って": VoiceCommand.UNMUTE,
    "listen off": VoiceCommand.LISTEN_OFF,
    "聞き取り停止": VoiceCommand.LISTEN_OFF,
    "listen on": VoiceCommand.LISTEN_ON,
    "聞き取り開始": VoiceCommand.LISTEN_ON,
    "stop": VoiceCommand.STOP,
    "停止": VoiceCommand.STOP,
    "緊急停止": VoiceCommand.STOP,
}


def parse_voice_command(text: str) -> VoiceCommand | None:
    normalized = " ".join(text.strip().lower().split())
    for prefix in ("/iris ", "iris ", "イリス "):
        if normalized.startswith(prefix):
            normalized = normalized[len(prefix) :].strip()
            break
    return _COMMAND_ALIASES.get(normalized)


@dataclass
class VoiceSession:
    """Safety state for a future Discord voice connection.

    This does not connect to Discord. It models the consent and privacy
    controls that the real Gateway/voice adapter must obey.
    """

    owner_id: str
    channel_id: str | None = None
    connected: bool = False
    listening: bool = False
    speaking: bool = False
    muted: bool = False
    record_audio: bool = False
    save_transcripts: bool = False
    participants: set[str] = field(default_factory=set)

    def apply_command(
        self, command: VoiceCommand, actor_id: str, channel_id: str | None = None
    ) -> str:
        if actor_id != self.owner_id:
            return "音声通話の操作は四季だけができます。"

        if command is VoiceCommand.JOIN:
            if not channel_id:
                return "参加するボイスチャンネルが分かりません。"
            self.channel_id = channel_id
            self.connected = True
            self.listening = True
            self.muted = False
            return (
                "ボイスチャンネルに参加しました。聞き取りは有効です。"
                "録音と文字起こしの保存はしません。"
                "止めるときは「イリス 聞き取り停止」または「イリス 退出」と言ってください。"
            )
        if command in (VoiceCommand.LEAVE, VoiceCommand.STOP):
            self.connected = False
            self.listening = False
            self.speaking = False
            self.channel_id = None
            self.participants.clear()
            return "ボイスチャンネルから退出しました。"
        if not self.connected:
            return "まだボイスチャンネルに参加していません。"
        if command is VoiceCommand.MUTE:
            self.muted = True
            self.speaking = False
            return "イリスをミュートしました。"
        if command is VoiceCommand.UNMUTE:
            self.muted = False
            return "イリスのミュートを解除しました。"
        if command is VoiceCommand.LISTEN_OFF:
            self.listening = False
            return "聞き取りを停止しました。"
        if command is VoiceCommand.LISTEN_ON:
            self.listening = True
            return "聞き取りを開始しました。録音と文字起こしの保存はしません。"
        return "分からないコマンドです。"

    def should_process_speech(self, speaker_id: str, *, addressed_to_iris: bool) -> bool:
        if not self.connected or not self.listening or self.muted:
            return False
        return speaker_id == self.owner_id or addressed_to_iris

    def barge_in(self) -> bool:
        """Stop Iris speaking when a person starts talking."""
        was_speaking = self.speaking
        self.speaking = False
        return was_speaking


def pcm16_rms_dbfs(pcm: bytes) -> float:
    """Return RMS level in dBFS for little-endian signed 16-bit PCM."""
    if len(pcm) < 2:
        return -math.inf
    usable = len(pcm) - (len(pcm) % 2)
    samples = struct.unpack(f"<{usable // 2}h", pcm[:usable])
    if not samples:
        return -math.inf
    mean_square = sum(sample * sample for sample in samples) / len(samples)
    if mean_square == 0:
        return -math.inf
    rms = math.sqrt(mean_square)
    return 20 * math.log10(rms / 32768)


def is_speech_frame(pcm: bytes, threshold_dbfs: float = -45.0) -> bool:
    return pcm16_rms_dbfs(pcm) >= threshold_dbfs
