import struct
import tempfile
import unittest
import wave
from pathlib import Path

from iris_core.voice_pipeline import (
    AudioSegment,
    AudioSource,
    EnergyVadSegmenter,
    Transcript,
    TranscriptBuffer,
    VoicePipeline,
    is_addressed_to_ayame,
    segment_wav_file,
)


def tone_pcm(seconds: float, sample_rate: int = 16000, amplitude: int = 8000) -> bytes:
    n = int(seconds * sample_rate)
    return struct.pack(f"<{n}h", *([amplitude, -amplitude] * (n // 2))[:n])


def silence_pcm(seconds: float, sample_rate: int = 16000) -> bytes:
    return b"\x00\x00" * int(seconds * sample_rate)


class FakeStt:
    def __init__(self, text: str = "こんにちは"):
        self.text = text
        self.calls: list[AudioSegment] = []

    def transcribe(self, segment: AudioSegment) -> str:
        self.calls.append(segment)
        return self.text


class VoicePipelineTest(unittest.TestCase):
    def test_vad_segments_speech_and_ignores_silence(self):
        seg = EnergyVadSegmenter(source=AudioSource.OWNER)
        out = seg.feed(silence_pcm(0.5) + tone_pcm(1.0) + silence_pcm(1.0), now=0.0)
        self.assertEqual(len(out), 1)
        self.assertTrue(0.9 <= out[0].duration_sec <= 1.9)
        self.assertEqual(seg.feed(silence_pcm(2.0), now=1.0), [])

    def test_ambient_off_by_default(self):
        stt = FakeStt()
        pipe = VoicePipeline(stt=stt)
        self.assertEqual(
            pipe.feed(AudioSource.AMBIENT, tone_pcm(1.0) + silence_pcm(1.0), now=0.0), []
        )
        self.assertEqual(stt.calls, [])

    def test_owner_transcribed_and_responded(self):
        pipe = VoicePipeline(stt=FakeStt("アヤメ、後ろ見て"))
        results = pipe.feed(AudioSource.OWNER, tone_pcm(1.0) + silence_pcm(1.0), now=10.0)
        self.assertEqual(len(results), 1)
        self.assertTrue(pipe.should_respond(results[0]))

    def test_ambient_only_when_addressed_and_owner_not_talking(self):
        pipe = VoicePipeline(stt=FakeStt("アヤメちゃん可愛いね"), ambient_enabled=True)
        results = pipe.feed(AudioSource.AMBIENT, tone_pcm(1.0) + silence_pcm(1.0), now=10.0)
        self.assertEqual(len(results), 1)
        self.assertTrue(pipe.should_respond(results[0]))
        # 四季が直近に話していたら ambient 起点では応答しない（四季優先）
        pipe.buffer.add(Transcript(AudioSource.OWNER, "ちょっと待って", created_at=10.0))
        self.assertFalse(pipe.should_respond(results[0]))

    def test_ambient_not_addressed_no_response(self):
        pipe = VoicePipeline(stt=FakeStt("今日のワールド綺麗だね"), ambient_enabled=True)
        results = pipe.feed(AudioSource.AMBIENT, tone_pcm(1.0) + silence_pcm(1.0), now=0.0)
        self.assertFalse(pipe.should_respond(results[0]))

    def test_transcript_buffer_expires(self):
        buf = TranscriptBuffer(ttl_sec=60.0)
        buf.add(Transcript(AudioSource.AMBIENT, "古い発話", created_at=0.0))
        self.assertTrue(buf.recent(now=30.0))
        self.assertEqual(buf.recent(now=61.0), [])

    def test_wake_word_detection(self):
        self.assertTrue(is_addressed_to_ayame("ねえアヤメ"))
        self.assertTrue(is_addressed_to_ayame("Ayame, look"))
        self.assertFalse(is_addressed_to_ayame("おちゃ"))

    def test_segment_wav_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "test.wav"
            pcm = silence_pcm(0.3) + tone_pcm(0.8) + silence_pcm(1.0)
            with wave.open(str(path), "wb") as wf:
                wf.setnchannels(1)
                wf.setsampwidth(2)
                wf.setframerate(16000)
                wf.writeframes(pcm)
            segments = segment_wav_file(path)
        self.assertEqual(len(segments), 1)
        self.assertIs(segments[0].source, AudioSource.OWNER)


if __name__ == "__main__":
    unittest.main()
