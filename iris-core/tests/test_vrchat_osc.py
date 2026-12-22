import unittest

from iris_core.vrchat_osc import (
    DeadReckoningMap, VRChatOSC, decode_message, encode_message, split_chatbox,
)


class EncodeDecodeTest(unittest.TestCase):
    def test_chatbox_round_trip(self):
        data = encode_message("/chatbox/input", "こんにちは、アヤメです", True, False)
        address, args = decode_message(data)
        self.assertEqual(address, "/chatbox/input")
        self.assertEqual(args, ["こんにちは、アヤメです", True, False])

    def test_avatar_parameter_types(self):
        for value in (True, 3, 0.5):
            _, args = decode_message(encode_message("/avatar/parameters/AyameMood", value))
            self.assertEqual(args, [value])

    def test_packet_is_multiple_of_four(self):
        self.assertEqual(len(encode_message("/chatbox/typing", True)) % 4, 0)

    def test_bad_address_rejected(self):
        with self.assertRaises(ValueError):
            encode_message("chatbox/input", "x")


class ChatboxSplitTest(unittest.TestCase):
    def test_short_text_one_chunk(self):
        self.assertEqual(split_chatbox("後ろに何かいる！"), ["後ろに何かいる！"])

    def test_long_text_split_within_limit(self):
        chunks = split_chatbox("あ" * 400)
        self.assertTrue(all(len(c) <= 144 for c in chunks))
        self.assertEqual("".join(chunks), "あ" * 400)


class FakeSocket:
    def __init__(self):
        self.sent = []

    def sendto(self, data, addr):
        self.sent.append((data, addr))

    def close(self):
        pass


class UDPSendTest(unittest.TestCase):
    def test_chatbox_packet(self):
        fake = FakeSocket()
        osc = VRChatOSC(sock=fake)
        self.assertEqual(osc.chatbox("テスト"), 1)
        data, addr = fake.sent[0]
        self.assertEqual(addr, ("127.0.0.1", 9000))
        address, args = decode_message(data)
        self.assertEqual(address, "/chatbox/input")
        self.assertEqual(args, ["テスト", True, False])


class CameraLookTest(unittest.TestCase):
    def test_look_behind_normalizes_to_minus_one(self):
        fake = FakeSocket()
        osc = VRChatOSC(sock=fake)
        yaw, pitch = osc.camera_look(-180.0, 30.0)
        self.assertEqual((yaw, pitch), (-1.0, 0.5))
        addresses = [decode_message(d)[0] for d, _ in fake.sent]
        self.assertEqual(addresses, ["/avatar/parameters/AyameCamYaw",
                                     "/avatar/parameters/AyameCamPitch"])

    def test_look_clamps_out_of_range(self):
        osc = VRChatOSC(sock=FakeSocket())
        self.assertEqual(osc.camera_look(999.0, -999.0), (1.0, -1.0))

    def test_scan_covers_full_circle(self):
        osc = VRChatOSC(sock=FakeSocket())
        yaws = [y for y, _ in osc.camera_scan(8)]
        self.assertEqual(yaws[0], -180.0)
        self.assertIn(0.0, yaws)
        self.assertEqual(len(yaws), 8)

    def test_pet_mode_validation(self):
        fake = FakeSocket()
        osc = VRChatOSC(sock=fake)
        osc.pet_mode(VRChatOSC.PET_SCOUT)
        address, args = decode_message(fake.sent[0][0])
        self.assertEqual((address, args), ("/avatar/parameters/AyamePetMode", [1]))
        with self.assertRaises(ValueError):
            osc.pet_mode(9)


class DeadReckoningTest(unittest.TestCase):
    def test_forward_walk_moves_north(self):
        m = DeadReckoningMap()
        m.reset()
        m.update_parameter("VelocityZ", 1.0, now=0.0)
        m.update_parameter("VelocityZ", 1.0, now=1.0)
        m.update_parameter("VelocityZ", 1.0, now=2.0)
        self.assertAlmostEqual(m.z, 2.0, places=5)
        self.assertAlmostEqual(m.x, 0.0, places=5)
        self.assertEqual(m.heading_label(), "北")

    def test_turn_then_walk_moves_east(self):
        m = DeadReckoningMap()
        m.reset()
        m.update_parameter("AngularY", 90.0, now=0.0)
        m.update_parameter("AngularY", 0.0, now=1.0)
        m.update_parameter("VelocityZ", 1.0, now=1.0)
        m.update_parameter("VelocityZ", 1.0, now=2.0)
        self.assertGreater(m.x, 0.9)
        self.assertEqual(m.heading_label(), "東")


if __name__ == "__main__":
    unittest.main()
