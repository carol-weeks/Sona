#!/usr/bin/env python3
"""A BrlAPI program for checks/braille-test.py, signing in to BRLTTY the way
Linda's braille driver does (the key in /etc/brlapi.key) and showing TEXT.

    braille-client.py LIBBRLAPI TEXT

Exit 3: BRLTTY turned it away. Exit 4: BRLTTY has no display.

Through BrlAPI's C library itself: BRLTTY's Python module crashes when a
connection is refused (it closes the connection it never opened), so it
can't tell "turned away" apart.
"""

import ctypes
import sys
import time


class Settings(ctypes.Structure):
    _fields_ = [("auth", ctypes.c_char_p), ("host", ctypes.c_char_p)]


def main():
    lib = ctypes.CDLL(sys.argv[1])
    lib.brlapi_strerror.restype = ctypes.c_char_p
    lib.brlapi_error_location.restype = ctypes.c_void_p
    wanted = Settings(b"keyfile:/etc/brlapi.key+polkit", None)
    if lib.brlapi_openConnection(ctypes.byref(wanted), None) < 0:
        reason = lib.brlapi_strerror(ctypes.c_void_p(lib.brlapi_error_location()))
        print(f"refused: {reason.decode(errors='replace')}")
        sys.exit(3)
    columns, rows = ctypes.c_uint(), ctypes.c_uint()
    lib.brlapi_getDisplaySize(ctypes.byref(columns), ctypes.byref(rows))
    print(f"display: {columns.value} by {rows.value}")
    if not columns.value * rows.value:
        lib.brlapi_closeConnection()
        sys.exit(4)
    if lib.brlapi_enterTtyModeWithPath(None, 0, None) < 0:
        print("couldn't take the display")
        sys.exit(5)
    lib.brlapi_writeText(0, sys.argv[2].encode())
    time.sleep(3)
    lib.brlapi_leaveTtyMode()
    lib.brlapi_closeConnection()


if __name__ == "__main__":
    main()
