import math
import struct
import unittest

from iris_core.discord_voice import (
    VoiceCommand,
    VoiceSession,
    is_speech_frame,
    parse_voice_command,
    pcm16_rms_dbfs,
)


class DiscordVoiceTest(unittest.TestCase):
    def test_parse_commands(self):
        self.assertIs(parse_voice_command("/iris join"), VoiceCommand.JOIN)
        self.assertIs(parse_voice_command("イリス 聞き取り停止"), VoiceCommand.LISTEN_OFF)
        self.assertIsNone(parse_voice_command("こんにちは"))

    def test_only_owner_can_join(self):
        session = VoiceSession(owner_id="owner")
        message = session.apply_command(VoiceCommand.JOIN, "someone", "voice-1")
        self.assertFalse(session.connected)
        self.assertIn("四季だけ", message)

    def test_join_announces_privacy_and_leave_clears_state(self):
        session = VoiceSession(owner_id="owner")
        message = session.apply_command(VoiceCommand.JOIN, "owner", "voice-1")
        self.assertTrue(session.connected)
        self.assertTrue(session.listening)
        self.assertFalse(session.record_audio)
        self.assertFalse(session.save_transcripts)
        self.assertIn("保存はしません", message)
        session.apply_command(VoiceCommand.LEAVE, "owner")
        self.assertFalse(session.connected)
        self.assertIsNone(session.channel_id)

    def test_listen_off_blocks_speech_processing(self):
        session = VoiceSession(owner_id="owner")
        session.apply_command(VoiceCommand.JOIN, "owner", "voice-1")
        self.assertTrue(session.should_process_speech("owner", addressed_to_iris=False))
        session.apply_command(VoiceCommand.LISTEN_OFF, "owner")
        self.assertFalse(session.should_process_speech("owner", addressed_to_iris=True))

    def test_barge_in_stops_speaking(self):
        session = VoiceSession(owner_id="owner")
        session.speaking = True
        self.assertTrue(session.barge_in())
        self.assertFalse(session.speaking)

    def test_pcm_level_and_vad(self):
        silence = b"\x00\x00" * 480
        tone = b"".join(
            struct.pack("<h", int(12000 * math.sin(2 * math.pi * 440 * i / 48000)))
            for i in range(480)
        )
        self.assertEqual(pcm16_rms_dbfs(silence), -math.inf)
        self.assertFalse(is_speech_frame(silence))
        self.assertTrue(is_speech_frame(tone))


if __name__ == "__main__":
    unittest.main()
