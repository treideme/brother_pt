"""Tests for opening a printer across libusb platforms."""

import unittest
from unittest import mock

import usb.core

from brother_pt import printer
from brother_pt.printer import BrotherPt


def _fake_device(kernel_driver_active):
    dev = mock.Mock()
    if isinstance(kernel_driver_active, BaseException):
        dev.is_kernel_driver_active.side_effect = kernel_driver_active
    else:
        dev.is_kernel_driver_active.return_value = kernel_driver_active
    return dev


class OpenPrinter(unittest.TestCase):
    def _open(self, dev):
        with mock.patch.object(printer, "find_printers", return_value=[dev]), \
                mock.patch.object(BrotherPt, "update_status"), \
                mock.patch.object(printer.usb.util, "dispose_resources"):
            BrotherPt()

    def test_windows_unsupported_kernel_driver_query_is_skipped(self):
        # libusb on Windows raises this for the kernel-driver query; the printer
        # must still open (WinUSB is already bound).
        dev = _fake_device(NotImplementedError("Operation not supported or unimplemented on this platform"))
        self._open(dev)
        dev.detach_kernel_driver.assert_not_called()
        dev.set_configuration.assert_called_once()

    def test_usb_error_on_kernel_driver_query_is_skipped(self):
        dev = _fake_device(usb.core.USBError("not supported"))
        self._open(dev)
        dev.set_configuration.assert_called_once()

    def test_linux_active_kernel_driver_is_detached(self):
        dev = _fake_device(True)
        self._open(dev)
        dev.detach_kernel_driver.assert_called_once_with(0)
        dev.set_configuration.assert_called_once()

    def test_no_kernel_driver_is_left_alone(self):
        dev = _fake_device(False)
        self._open(dev)
        dev.detach_kernel_driver.assert_not_called()


if __name__ == "__main__":
    unittest.main()
