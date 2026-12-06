"""Wire-framing tests for the DInput report format."""

from __future__ import annotations

import unittest

from flydigi import protocol as P
from flydigi.hidraw import parse_report_descriptor, parse_report_sizes


class CommandTests(unittest.TestCase):
    def test_short_command_is_padded_to_12_bytes(self) -> None:
        self.assertEqual(P.command(P.CMD_DEVICE_INFO), bytes([5, 0xEC] + [0] * 10))
        self.assertEqual(P.command(P.CMD_READ_CONFIG, 2), bytes([5, 0xEB, 2] + [0] * 9))

    def test_read_random_id_packet(self) -> None:
        packet = P.read_random_id(0)
        self.assertEqual(packet[:4], bytes([5, 0x50, 0x02, 0x00]))
        self.assertEqual(packet[4], sum(packet[:4]) & 0xFF)  # checksum
        self.assertEqual(len(packet), 12)

    def test_save_packet_layout(self) -> None:
        packet = P.save_to_flash(0x1235)
        self.assertEqual(packet[:5], bytes([5, 0x50, 0x03, 0x12, 0x35]))
        self.assertEqual(packet[5], sum(packet[:5]) & 0xFF)
        self.assertEqual(len(packet), 12)

    def test_read_random_id_checksum_position(self) -> None:
        packet = P.read_random_id(2)
        self.assertEqual(packet[:4], bytes([5, 0x50, 0x02, 0x02]))
        self.assertEqual(packet[4], sum(packet[:4]) & 0xFF)
        self.assertEqual(packet[5:], bytes(7))

    def test_session_save_commits_id_plus_one(self) -> None:
        class FakeLink:
            def __init__(self) -> None:
                self.written = b""

            def drain(self) -> None:
                pass

            def write_report(self, packet: bytes) -> None:
                self.written = packet

            def read_report(self, timeout: float, size: int = 64) -> None:
                return None

        link = FakeLink()
        self.assertFalse(P.Session(link).save(0x1234, timeout=0.01))
        self.assertEqual(link.written[:5], bytes([5, 0x50, 0x03, 0x12, 0x35]))


class ParcelTests(unittest.TestCase):
    def test_write_header_and_parcels(self) -> None:
        blob = bytes(range(25))
        packets = P.write_config_packets(blob, slot=3)
        self.assertEqual(len(packets), 1 + 3)
        self.assertEqual(packets[0][:5], bytes([5, 0xEA, 3, 0xA0, 3]))
        self.assertEqual(len(packets[0]), 14)
        self.assertEqual(packets[1][:2], bytes([5, 0x22]))
        self.assertEqual(packets[1][2:12], blob[0:10])
        self.assertEqual(packets[1][12:], bytes([0xA0, 0]))
        self.assertEqual(packets[3][2:7], blob[20:25])
        self.assertEqual(packets[3][13], 2)

    def test_790_byte_blob_needs_79_parcels(self) -> None:
        packets = P.write_config_packets(bytes(790))
        self.assertEqual(packets[0][2], 79)
        self.assertEqual(len(packets), 80)


class DescriptorTests(unittest.TestCase):
    def test_application_collections(self) -> None:
        # Vendor page 0xFFA0, usage 0x01, Application collection.
        descriptor = bytes([0x06, 0xA0, 0xFF, 0x09, 0x01, 0xA1, 0x01, 0xC0])
        self.assertEqual(parse_report_descriptor(descriptor), ((0xFFA0, 1),))

    def test_output_report_size_includes_report_id(self) -> None:
        descriptor = bytes(
            [
                0x06, 0xA0, 0xFF,  # usage page 0xFFA0
                0x09, 0x01,        # usage 1
                0xA1, 0x01,        # collection application
                0x85, 0x05,        # report id 5
                0x75, 0x08,        # report size 8
                0x95, 0x3E,        # report count 62
                0x91, 0x02,        # output
                0x95, 0x1F,        # report count 31
                0x81, 0x02,        # input
                0xC0,
            ]
        )
        sizes = parse_report_sizes(descriptor)
        self.assertEqual(sizes[(9, 5)], 63)
        self.assertEqual(sizes[(8, 5)], 32)

    def test_output_report_size_without_report_id(self) -> None:
        descriptor = bytes([0x75, 0x08, 0x95, 0x0C, 0x91, 0x02])
        self.assertEqual(parse_report_sizes(descriptor)[(9, 0)], 12)


class FakeAckLink:
    """Emulates just enough of the pad for a config write."""

    def __init__(self, ack: bool = True) -> None:
        self.ack = ack
        self.queue: list[bytes] = []
        self.writes: list[bytes] = []

    def drain(self) -> None:
        self.queue.clear()

    def write_report(self, packet: bytes) -> None:
        self.writes.append(packet)
        if not self.ack:
            return
        reply = bytearray(31)
        reply[0] = 4
        reply[15] = 234
        if packet[1] == 0xEA:
            reply[3] = 0xFF
        elif packet[1] == 0x22:
            reply[3] = packet[13] + 1  # 1-based ack
        else:
            return
        self.queue.append(bytes(reply))

    def read_report(self, timeout: float, size: int = 64) -> bytes | None:
        return self.queue.pop(0) if self.queue else None


class WriteTransferTests(unittest.TestCase):
    def test_write_waits_for_one_ack_per_packet(self) -> None:
        link = FakeAckLink()
        P.Session(link).write_config_blob(bytes(range(25)), timeout=0.01)
        self.assertEqual(len(link.writes), 4)  # header + 3 parcels
        self.assertEqual([p[13] for p in link.writes[1:]], [0, 1, 2])

    def test_missing_ack_raises(self) -> None:
        link = FakeAckLink(ack=False)
        with self.assertRaises(P.ProtocolError):
            P.Session(link).write_config_blob(bytes(10), retries=1, timeout=0.001)


if __name__ == "__main__":
    unittest.main()
