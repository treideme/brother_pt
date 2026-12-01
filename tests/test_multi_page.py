"""Tests for printing several labels as one job."""

import unittest
from unittest import mock

from brother_pt import cmd, printer
from brother_pt.printer import BrotherPt


def _status(status_type):
    reply = bytearray(cmd.STATUS_MESSAGE_LENGTH)
    reply[cmd.StatusOffsets.STATUS_TYPE] = status_type
    return bytes(reply)


class FakeDevice:
    """Records what the host writes; answers each print command like the printer:
    "printing completed", then a phase change."""

    def __init__(self):
        self.writes = []
        self.replies = []

    def write(self, endpoint, data, timeout):
        data = bytes(data)
        self.writes.append(data)
        if data in (cmd.print_page(), cmd.print_with_feeding()):
            self.replies += [_status(cmd.StatusType.PRINTING_COMPLETED), _status(cmd.StatusType.PHASE_CHANGE)]
        return len(data)

    def read(self, endpoint, length, timeout):
        return self.replies.pop(0) if self.replies else b""


def _printer(dev):
    pt = BrotherPt.__new__(BrotherPt)
    pt._dev = dev
    pt._media_width = 24
    return pt


def _page(rows=4):
    return bytes(cmd.LINE_LENGTH_BYTES * rows)


class PrintPages(unittest.TestCase):
    def setUp(self):
        patcher = mock.patch.object(printer.usb.util, "dispose_resources")
        patcher.start()
        self.addCleanup(patcher.stop)

    def test_one_job_with_a_cut_after_every_page(self):
        dev = FakeDevice()
        _printer(dev).print_pages([_page(), _page(), _page()], margin_px=14, cut=True)

        self.assertEqual(dev.writes.count(cmd.enter_dynamic_command_mode()), 1)
        infos = [w for w in dev.writes if w.startswith(b"\x1b\x69\x7a")]
        self.assertEqual([info[11] for info in infos], [0, 1, 1])  # n9: first page, then later pages
        ends = [w for w in dev.writes if w in (cmd.print_page(), cmd.print_with_feeding())]
        self.assertEqual(ends, [cmd.print_page(), cmd.print_page(), cmd.print_with_feeding()])
        self.assertEqual(dev.writes.count(cmd.set_mode(cmd.Mode.AUTO_CUT)), 3)
        self.assertEqual(dev.writes.count(cmd.margin_amount(14)), 3)

    def test_waits_for_each_page_before_sending_the_next(self):
        dev = FakeDevice()
        pt = _printer(dev)
        sent_info_with_pending_reply = []
        original_write = dev.write

        def write(endpoint, data, timeout):
            if bytes(data).startswith(b"\x1b\x69\x7a"):
                sent_info_with_pending_reply.append(bool(dev.replies))
            return original_write(endpoint, data, timeout)

        dev.write = write
        pt.print_pages([_page(), _page()], margin_px=0)
        self.assertEqual(sent_info_with_pending_reply, [False, False])
        self.assertEqual(dev.replies, [])

    def test_single_page_is_unchanged(self):
        dev = FakeDevice()
        _printer(dev).print_data(_page(), 0)
        ends = [w for w in dev.writes if w in (cmd.print_page(), cmd.print_with_feeding())]
        self.assertEqual(ends, [cmd.print_with_feeding()])
        info = next(w for w in dev.writes if w.startswith(b"\x1b\x69\x7a"))
        self.assertEqual(info[11], 0)

    def test_printer_error_is_raised(self):
        dev = FakeDevice()

        def write(endpoint, data, timeout):
            dev.writes.append(bytes(data))
            if bytes(data) == cmd.print_with_feeding():
                error = bytearray(_status(cmd.StatusType.ERROR_OCCURRED))
                error[8] = 0x01
                dev.replies.append(bytes(error))
            return len(data)

        dev.write = write
        with self.assertRaisesRegex(RuntimeError, "no media"):
            _printer(dev).print_pages([_page()], margin_px=0)


if __name__ == "__main__":
    unittest.main()
