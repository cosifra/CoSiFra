# This python script mimics the TraCIBuffer class, C++ implementaiton  of Veins for serealizing and deserializing the TraCI messages.


#
# Copyright (C) 2026 Touhid Hossain Pritom <pritom.touhid@gmail.com>
#
# Documentation for these modules is at https://www.cms-labs.org/research/software/cosifra/
#
# SPDX-License-Identifier: GPL-2.0-or-later
#
# This program is free software; you can redistribute it and/or modify
# it under the terms of the GNU General Public License as published by
# the Free Software Foundation; either version 2 of the License, or
# (at your option) any later version.
#
# This program is distributed in the hope that it will be useful,
# but WITHOUT ANY WARRANTY; without even the implied warranty of
# MERCHANTABILITY or FITNESS FOR A PARTICULAR PURPOSE.  See the
# GNU General Public License for more details.
#
# You should have received a copy of the GNU General Public License
# along with this program; if not, write to the Free Software
# Foundation, Inc., 59 Temple Place, Suite 330, Boston, MA  02111-1307  USA
#

import struct
import sys
import logWrapper as logWrapper


# wrapper classes to emulate fixed-size C++ container type
# --------------------------------------------------------
class uint8_t(int):
    """Marker class for an 8-bit unsigned integer (1 byte)"""
    pass

class uint32_t(int):
    """Marker class for a 32-bit unsigned integer (4 bytes)"""
    pass

class double_t(float):
    """Marker class for an 8-byte double-precision float"""
    pass

class simtime_t(float):
    
    """Marker class for simtime. Can be stored as double or 32-bit int"""
    pass

class str_t(str):
    
    pass


# Position type (mimicking a simple TraCICoord from the C++ code)

class TraCICoord:
    def __init__(self, x=0.0, y=0.0):
        self.x = x
        self.y = y

    def __repr__(self):
        return f"TraCICoord(x={self.x}, y={self.y})"

# The Python TraCIBuffer class that mimics veins' C++ TraCIBuffer

class TraCIBuffer:
    

    # Class variable that mirrors the static "timeAsDouble" in C++
    _timeAsDouble = True

    def __init__(self, buf=b""):
        self.buf = bytearray(buf)
        self.buf_index = 0


    @staticmethod
    def setTimeType(val_is_double):
        
        TraCIBuffer._timeAsDouble = bool(val_is_double)

    def eof(self):
        """Return True if the read index is at or past the end of the buffer."""
        return self.buf_index >= len(self.buf)

    def set(self, buf):
        """Reset the buffer to new data and set the read index to 0."""
        self.buf = bytearray(buf)
        self.buf_index = 0

    def clear(self):
        """Clear the buffer."""
        self.set(b"")

    def str(self):
        
        return self.buf[self.buf_index:].decode("utf-8", errors="replace")

    def get_bytes(self):
        """Return the entire buffer (from start to end) as immutable bytes."""
        return bytes(self.buf)
    
    def get_unread_bytes_length(self):
        return len(self.buf) - self.buf_index

    def hex_str(self):
        """
        Return a string of hex bytes (from the *current* read index
        to the end), separated by spaces, e.g. "00 00 00 0e".
        """
        return " ".join(f"{b:02x}" for b in self.buf[self.buf_index:])

    @staticmethod
    def is_big_endian():
        
        return sys.byteorder == "big"

    

    def write_uint8(self, value: int):
        self.buf += struct.pack("!B", value & 0xFF)

    def read_uint8(self) -> int:
        if self.eof() or (self.buf_index + 1 > len(self.buf)):
            raise RuntimeError("Attempted to read past end of buffer (uint8)")
        val = struct.unpack_from("!B", self.buf, self.buf_index)[0]
        self.buf_index += 1
        return val

    def write_uint32(self, value: int):
        self.buf += struct.pack("!I", value & 0xFFFFFFFF)

    def read_uint32(self) -> int:
        size = 4
        if self.eof() or (self.buf_index + size > len(self.buf)):
            raise RuntimeError("Attempted to read past end of buffer (uint32)")
        val = struct.unpack_from("!I", self.buf, self.buf_index)[0]
        self.buf_index += size
        return val

    def write_double(self, value: float):
        self.buf += struct.pack("!d", float(value))

    def read_double(self) -> float:
        size = 8
        if self.eof() or (self.buf_index + size > len(self.buf)):
            raise RuntimeError("Attempted to read past end of buffer (double)")
        val = struct.unpack_from("!d", self.buf, self.buf_index)[0]
        self.buf_index += size
        return val

    

    def write_string(self, s: str):
        encoded = s.encode("utf-8", errors="replace")
        length = len(encoded)
        # Write the length as 4 bytes
        self.write_uint32(length)
        # Then the string data
        self.buf += encoded

    def read_string(self) -> str:
        length = self.read_uint32()
        if length == 0:
            return ""
        if self.eof() or (self.buf_index + length > len(self.buf)):
            raise RuntimeError("Attempted to read past end of buffer (string)")
        s = self.buf[self.buf_index : self.buf_index + length].decode("utf-8", errors="replace")
        self.buf_index += length
        return s

    # Simtime (simtime_t) read/write
    # If timeAsDouble == True, store as 8-byte double
    # else store as 4-byte uint32

    def write_simtime(self, t: simtime_t):
        if TraCIBuffer._timeAsDouble:
            self.write_double(float(t))
        else:
            # store as 32-bit integer (e.g. ms)
            self.write_uint32(int(t))

    def read_simtime(self) -> simtime_t:
        if TraCIBuffer._timeAsDouble:
            return simtime_t(self.read_double())
        else:
            return simtime_t(self.read_uint32())

    # "Byte or Full" logic (read/writeByteOrFull in C++)
    #
    # If value < 256 => just write one byte
    # else write 0, then 4-byte value

    def write_byte_or_full(self, value: int):
        if 0 <= value < 256:
            self.write_uint8(value)
        else:
            # Write a single 0 byte, then the 4-byte representation
            self.write_uint8(0)
            self.write_uint32(value)

    def read_byte_or_full(self) -> int:
        short_val = self.read_uint8()
        # If short_val > 0 or we're at EOF => return short_val
        if short_val > 0 or self.eof():
            return short_val
        # else read a 32-bit integer
        return self.read_uint32()

    # read a single 8-bit "type" field and compare to expected_type,
    # then read a 32-bit value

    def read_type_checked_uint32(self, expected_type: int) -> int:
        actual_type = self.read_uint8()
        if actual_type != expected_type:
            raise AssertionError(f"Type mismatch: {actual_type} != {expected_type}")
        return self.read_uint32()

    

    def read_buffer(self, size: int) -> bytes:
        if self.eof() or (self.buf_index + size > len(self.buf)):
            raise RuntimeError("Attempted to read past end of buffer (readBuffer)")
        data = self.buf[self.buf_index : self.buf_index + size]
        self.buf_index += size
        # If you want to emulate "reverse if system is LE" logic from C++:
        if not self.is_big_endian():
            data = data[::-1]  # reverse the bytes
        return bytes(data)

    

    def write_traci_coord(self, coord: TraCICoord):
        # For example, write a fixed marker (0x01)
        self.write_uint8(0x01)
        self.write_double(coord.x)
        self.write_double(coord.y)

    def read_traci_coord(self) -> TraCICoord:
        pos_type = self.read_uint8()
        if pos_type != 0x01:
            raise RuntimeError(f"Invalid position type: {pos_type}")
        x = self.read_double()
        y = self.read_double()
        return TraCICoord(x, y)

    # Operator overloading (<< and >>) to emulate C++ implementation.
    def __lshift__(self, other):
        """
        Emulate C++ "buffer << value".
        """
        if isinstance(other, uint8_t):
            self.write_uint8(other)
        elif isinstance(other, uint32_t):
            self.write_uint32(other)
        elif isinstance(other, double_t):
            self.write_double(other)
        elif isinstance(other, simtime_t):
            # write using the current timeAsDouble setting
            self.write_simtime(other)
        elif isinstance(other, str_t) or isinstance(other, str):
            self.write_string(str(other))
        elif isinstance(other, TraCICoord):
            self.write_traci_coord(other)
        else:
            # Fallback: if it's a plain Python int, treat as 32-bit
            # (like a default in C++ if you declared it as 'uint32_t')
            if isinstance(other, int):
                self.write_uint32(other)
            # if it's a float, treat as double
            elif isinstance(other, float):
                self.write_double(other)
            else:
                raise TypeError(f"Unsupported type for << operator: {type(other)}")
        return self

    def __rshift__(self, tp):
        """
        x = buffer >> uint8_t    # reads 1 byte; y = buffer >> uint32_t   # reads 4 bytes; s = buffer >> str_t      # reads a string
        """
        if tp is uint8_t:
            return uint8_t(self.read_uint8())
        elif tp is uint32_t:
            return uint32_t(self.read_uint32())
        elif tp is double_t:
            return double_t(self.read_double())
        elif tp is simtime_t:
            return simtime_t(self.read_simtime())
        elif tp is str_t or tp is str:
            return str_t(self.read_string())
        elif tp is TraCICoord:
            return self.read_traci_coord()
        else:
            raise TypeError(f"Unsupported type for >> operator: {tp}")

########################################################################
# DEMO
########################################################################
# if __name__ == "__main__":
#     # Create buffer
#     buf = TraCIBuffer()

#     # Use "tiny wrapper classes" to specify the intended type
#     # This ensures we EXACTLY replicate "if it's a uint8_t in C++" => 1 byte
#     buf << uint8_t(14)          # 1 byte
#     buf << uint32_t(14)         # 4 bytes
#     buf << double_t(56.78)      # 8 bytes
#     buf << str_t("Hello")       # 4 bytes (length) + data

#     # Write simtime_t (by default stored as double)
#     buf << simtime_t(123.456)

#     # Write a coordinate
#     coord = TraCICoord(1.0, 2.5)
#     buf << coord

#     print("Buffer content (hex):", buf.hex_str())

#     # Reset index to read them back
#     buf.buf_index = 0

#     # Now read them back (in the exact order) using >> operator
#     # The type we pass tells the buffer how many bytes to read
#     a = buf >> uint8_t
#     b = buf >> uint32_t
#     c = buf >> double_t
#     d = buf >> str_t
#     e = buf >> simtime_t
#     f = buf >> TraCICoord

#     print("Read values:")
#     print("  uint8_t  =", a)
#     print("  uint32_t =", b)
#     print("  double_t =", c)
#     print("  string   =", d)
#     print("  simtime_t=", e)
#     print("  coord    =", f)
