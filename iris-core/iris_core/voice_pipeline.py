"""音声パイプラインの試作（VRChatペット／Discord音声で共通利用想定）。

設計方針（PET_AYAME.md の音声節に対応）:
- 四季のマイク（owner）とデスクトップ音声（ambient=周りの声）を別経路で扱う。
  ambient は既定オフで、明示的に有効化された時だけ処理する。
- 録音・文字起こしは永続保存しない。文字起こしはTTL付きメモリ内バッファのみ。
- VADで声が入った区間だけSTTへ渡す。ここでは依存なしのエネルギーVADを
  試作用に実装し、本番は Silero VAD 等へ差し替え可能なインターフェースにする。
- 同時発話時は四季（owner）を優先し、ambient は文脈としてだけ保持する。

重いモデルはここでは読み込まない。STT/TTS は Protocol で定義し、
faster-whisper / VOICEVOX 等の実装は連携アプリ側で注入する。
"""

from __future__ import annotations

import math
import struct
import time
import wave
from dataclasses import dataclass, field
from enum import Enum
from pathlib import Path
from typing import Callable, Iterable, Protocol


class AudioSource(Enum):
    OWNER = "owner"      # 四季のマイク（優先）
    AMBIENT = "ambient"  # デスクトップ音声＝周りの声（既定オフ）


@dataclass(frozen=True)
class AudioSegment:
    source: AudioSource
    pcm16: bytes          # 16kHz mono 16bit PCM を想定
    sample_rate: int = 16000
    started_at: float = 0.0

    @property
    def duration_sec(self) -> float:
        return len(self.pcm16) / 2 / self.sample_rate


@dataclass(frozen=True)
class Transcript:
    source: AudioSource
    text: str
    created_at: float


class SpeechToText(Protocol):
    def transcribe(self, segment: AudioSegment) -> str: ...


class TextToSpeech(Protocol):
    def synthesize(self, text: str) -> bytes: ...  # WAV bytes を想定


def pcm16_rms_dbfs(pcm: bytes) -> float:
    if len(pcm) < 2:
        return -math.inf
    usable = len(pcm) - (len(pcm) % 2)
    samples = struct.unpack(f"<{usable // 2}h", pcm[:usable])
    if not samples:
        return -math.inf
    mean_square = sum(s * s for s in samples) / len(samples)
    if mean_square == 0:
        return -math.inf
    return 20 * math.log10(math.sqrt(mean_square) / 32768)


@dataclass
class EnergyVadSegmenter:
    """エネルギー閾値による簡易VAD区切り（試作用）。

    本番では Silero VAD（約2MB、CPUで32msチャンクを1ms未満）への
    差し替えを想定。インターフェースは feed() -> 区間リスト で固定する。
    """

    source: AudioSource
    sample_rate: int = 16000
    frame_ms: int = 32
    threshold_dbfs: float = -45.0
    # 発話開始とみなす連続フレーム数（誤検知抑制）
    start_frames: int = 3
    # 発話終了とみなす無音の長さ
    end_silence_ms: int = 600
    # 頭切れ防止に発話直前の音を少し含める
    pre_roll_ms: int = 160
    max_segment_sec: float = 30.0

    _buffer: bytearray = field(default_factory=bytearray)
    _pre_roll: bytearray = field(default_factory=bytearray)
    _in_speech: bool = False
    _loud_run: int = 0
    _silence_ms: int = 0
    _segment_started_at: float = 0.0

    @property
    def _frame_bytes(self) -> int:
        return int(self.sample_rate * self.frame_ms / 1000) * 2

    def feed(self, pcm16: bytes, *, now: float | None = None) -> list[AudioSegment]:
        now = time.monotonic() if now is None else now
        out: list[AudioSegment] = []
        frame = self._frame_bytes
        for i in range(0, len(pcm16) - frame + 1, frame):
            chunk = pcm16[i : i + frame]
            loud = pcm16_rms_dbfs(chunk) >= self.threshold_dbfs
            if not self._in_speech:
                self._pre_roll.extend(chunk)
                keep = int(self.sample_rate * self.pre_roll_ms / 1000) * 2
                if len(self._pre_roll) > keep:
                    del self._pre_roll[: len(self._pre_roll) - keep]
                self._loud_run = self._loud_run + 1 if loud else 0
                if self._loud_run >= self.start_frames:
                    self._in_speech = True
                    self._silence_ms = 0
                    self._segment_started_at = now
                    self._buffer = bytearray(self._pre_roll)
                    self._pre_roll.clear()
            else:
                self._buffer.extend(chunk)
                self._silence_ms = 0 if loud else self._silence_ms + self.frame_ms
                too_long = len(self._buffer) / 2 / self.sample_rate >= self.max_segment_sec
                if self._silence_ms >= self.end_silence_ms or too_long:
                    out.append(self._flush())
        return out

    def flush(self) -> AudioSegment | None:
        if self._in_speech and self._buffer:
            return self._flush()
        return None

    def _flush(self) -> AudioSegment:
        seg = AudioSegment(
            source=self.source,
            pcm16=bytes(self._buffer),
            sample_rate=self.sample_rate,
            started_at=self._segment_started_at,
        )
        self._buffer.clear()
        self._in_speech = False
        self._loud_run = 0
        self._silence_ms = 0
        return seg


@dataclass
class TranscriptBuffer:
    """TTL付きのメモリ内文字起こしバッファ。永続保存はしない。"""

    ttl_sec: float = 60.0
    _items: list[Transcript] = field(default_factory=list)

    def add(self, transcript: Transcript) -> None:
        self._items.append(transcript)
        self._expire(transcript.created_at)

    def _expire(self, now: float) -> None:
        self._items = [t for t in self._items if now - t.created_at <= self.ttl_sec]

    def recent(self, now: float, source: AudioSource | None = None) -> list[Transcript]:
        self._expire(now)
        return [t for t in self._items if source is None or t.source is source]


WAKE_WORDS = ("アヤメ", "あやめ", "ayame")


def is_addressed_to_ayame(text: str) -> bool:
    lowered = text.lower()
    return any(w in lowered for w in WAKE_WORDS)


@dataclass
class VoicePipeline:
    """VAD→STT→優先判定まで。返事生成（LLM）とTTSは呼び出し側。"""

    stt: SpeechToText
    ambient_enabled: bool = False  # 周りの声は既定オフ
    buffer: TranscriptBuffer = field(default_factory=TranscriptBuffer)
    _segmenters: dict[AudioSource, EnergyVadSegmenter] = field(default_factory=dict)

    def _segmenter(self, source: AudioSource) -> EnergyVadSegmenter:
        if source not in self._segmenters:
            self._segmenters[source] = EnergyVadSegmenter(source=source)
        return self._segmenters[source]

    def feed(self, source: AudioSource, pcm16: bytes, *, now: float | None = None) -> list[Transcript]:
        if source is AudioSource.AMBIENT and not self.ambient_enabled:
            return []  # 既定オフ: 周りの声は処理しない
        now = time.monotonic() if now is None else now
        results: list[Transcript] = []
        for segment in self._segmenter(source).feed(pcm16, now=now):
            text = self.stt.transcribe(segment).strip()
            if not text:
                continue
            transcript = Transcript(source=source, text=text, created_at=now)
            self.buffer.add(transcript)
            results.append(transcript)
        return results

    def should_respond(self, transcript: Transcript) -> bool:
        """四季の発話には応答する。周りの声は「アヤメ」と呼ばれた時だけ。

        同時発話時は四季優先: ambient は文脈バッファに残るだけで、
        四季の発話が直近にある場合は ambient 起点の応答をしない。
        """
        if transcript.source is AudioSource.OWNER:
            return True
        if not is_addressed_to_ayame(transcript.text):
            return False
        recent_owner = self.buffer.recent(transcript.created_at, AudioSource.OWNER)
        return not recent_owner


def read_wav_pcm16_mono(path: str | Path) -> tuple[bytes, int]:
    """WAVファイル入力（試作用）。16bit PCM、ステレオは左chのみ取る。"""
    with wave.open(str(path), "rb") as wf:
        if wf.getsampwidth() != 2:
            raise ValueError("16bit PCM WAVのみ対応")
        channels = wf.getnchannels()
        rate = wf.getframerate()
        frames = wf.readframes(wf.getnframes())
    if channels == 2:
        frames = b"".join(frames[i : i + 2] for i in range(0, len(frames), 4))
    elif channels != 1:
        raise ValueError("モノラル/ステレオWAVのみ対応")
    return frames, rate


def segment_wav_file(
    path: str | Path,
    source: AudioSource = AudioSource.OWNER,
    segmenter_factory: Callable[[AudioSource, int], EnergyVadSegmenter] | None = None,
) -> list[AudioSegment]:
    pcm, rate = read_wav_pcm16_mono(path)
    factory = segmenter_factory or (lambda s, r: EnergyVadSegmenter(source=s, sample_rate=r))
    segmenter = factory(source, rate)
    segments = segmenter.feed(pcm, now=0.0)
    tail = segmenter.flush()
    if tail is not None:
        segments.append(tail)
    return segments
