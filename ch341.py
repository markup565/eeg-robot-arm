"""
CH341A USB-I2C bridge wrapper via CH341DLLA64.dll (WCH driver).

Provides a thin, Pythonic interface over the few DLL calls we need:
  - open / close the device
  - set I2C bus speed
  - read / write byte arrays at a given 7-bit I2C address
"""

from __future__ import annotations

import ctypes
from ctypes import c_ulong, c_ubyte, c_void_p, POINTER, byref


# I2C bus speed selectors accepted by CH341SetStream.
I2C_SPEED_LOW_20K = 0x00
I2C_SPEED_STD_100K = 0x01
I2C_SPEED_FAST_400K = 0x02
I2C_SPEED_HIGH_750K = 0x03


class CH341Error(RuntimeError):
    pass


class CH341:
    """One CH341A device (by index — usually 0 if only one is plugged in)."""

    def __init__(self, index: int = 0, dll_path: str = r"C:\Windows\System32\CH341DLLA64.Dll"):
        self._index = c_ulong(index)
        self._dll = ctypes.WinDLL(dll_path)
        self._handle: int | None = None

        # Function prototypes — keep this list minimal and explicit.
        self._dll.CH341OpenDevice.argtypes = [c_ulong]
        self._dll.CH341OpenDevice.restype = c_void_p

        self._dll.CH341CloseDevice.argtypes = [c_ulong]
        self._dll.CH341CloseDevice.restype = None

        self._dll.CH341SetStream.argtypes = [c_ulong, c_ulong]
        self._dll.CH341SetStream.restype = ctypes.c_bool

        # CH341StreamI2C(index, writeLen, writeBuf, readLen, readBuf)
        self._dll.CH341StreamI2C.argtypes = [
            c_ulong, c_ulong, c_void_p, c_ulong, c_void_p
        ]
        self._dll.CH341StreamI2C.restype = ctypes.c_bool

    def open(self) -> None:
        handle = self._dll.CH341OpenDevice(self._index)
        # INVALID_HANDLE_VALUE on Win64 is -1 cast to pointer.
        if handle is None or handle == 0xFFFFFFFFFFFFFFFF:
            raise CH341Error(f"CH341OpenDevice({self._index.value}) failed — device not found or busy")
        self._handle = handle

    def close(self) -> None:
        if self._handle is not None:
            self._dll.CH341CloseDevice(self._index)
            self._handle = None

    def set_i2c_speed(self, speed: int = I2C_SPEED_STD_100K) -> None:
        ok = self._dll.CH341SetStream(self._index, c_ulong(speed))
        if not ok:
            raise CH341Error("CH341SetStream failed")

    def i2c_write(self, addr7: int, data: bytes) -> None:
        """Write `data` to 7-bit I2C address `addr7`."""
        # CH341 expects the 8-bit addr-with-W-bit as the first byte of the write buffer.
        write_byte_addr = (addr7 << 1) & 0xFE
        buf = bytes([write_byte_addr]) + bytes(data)
        write_buf = (c_ubyte * len(buf))(*buf)
        ok = self._dll.CH341StreamI2C(
            self._index,
            c_ulong(len(buf)),
            ctypes.cast(write_buf, c_void_p),
            c_ulong(0),
            None,
        )
        if not ok:
            raise CH341Error(f"i2c_write to 0x{addr7:02X} failed (NACK or bus error)")

    def i2c_read(self, addr7: int, write: bytes, read_len: int) -> bytes:
        """Write `write` then read `read_len` bytes from `addr7` (combined transaction)."""
        write_byte_addr = (addr7 << 1) & 0xFE
        wbuf_bytes = bytes([write_byte_addr]) + bytes(write)
        write_buf = (c_ubyte * len(wbuf_bytes))(*wbuf_bytes)
        read_buf = (c_ubyte * read_len)()
        ok = self._dll.CH341StreamI2C(
            self._index,
            c_ulong(len(wbuf_bytes)),
            ctypes.cast(write_buf, c_void_p),
            c_ulong(read_len),
            ctypes.cast(read_buf, c_void_p),
        )
        if not ok:
            raise CH341Error(f"i2c_read from 0x{addr7:02X} failed")
        return bytes(read_buf)

    def scan(self) -> list[int]:
        """Probe every 7-bit address (0x03..0x77) and return those that ACK a 0-byte read."""
        found: list[int] = []
        for addr in range(0x03, 0x78):
            try:
                # A zero-length write probes whether the slave ACKs its address.
                # CH341 doesn't expose a true 0-byte transaction reliably, so do a 1-byte read.
                self.i2c_read(addr, b"", 1)
                found.append(addr)
            except CH341Error:
                pass
        return found

    def __enter__(self) -> "CH341":
        self.open()
        return self

    def __exit__(self, *exc) -> None:
        self.close()
