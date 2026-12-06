#!/usr/bin/env python3
"""A stand-in braille display for checks/braille-test.py: a CombiBraille
(BRLTTY's cb driver) on a pseudo-terminal, the way Linda's own BRLTTY test
makes one. BRLTTY reaches it at the link given (serial:LINK). Every set of
cells BRLTTY writes is added to the file given as one line of numbers, dot
1 the lowest bit, so the test can read what the display shows.

    braille-standin.py LINK CELLS-FILE
"""

import os
import select
import sys
import tty

ESC = 0x1B
IDENTITY = ord("?")
WRITE = ord("B")
# A CombiBraille has five status cells before its text cells, and the model
# whose identity is 1 has 40 text cells.
STATUS_CELLS = 5
COLUMNS = 40
MODEL = 1
# The bit a CombiBraille gives each dot, dot 1 first.
DOT_BITS = (0x01, 0x02, 0x04, 0x80, 0x40, 0x20, 0x08, 0x10)


def main():
    link, cells_file = sys.argv[1], sys.argv[2]
    master, slave = os.openpty()
    # Raw before BRLTTY opens it, so that nothing it is sent echoes back.
    tty.setraw(slave)
    name = os.ttyname(slave)
    # BRLTTY runs as its own user.
    os.chmod(name, 0o666)
    temporary = link + ".new"
    if os.path.lexists(temporary):
        os.unlink(temporary)
    os.symlink(name, temporary)
    os.replace(temporary, link)
    print(f"stand-in display at {link} ({name})", flush=True)
    buffer = b""
    while True:
        ready, _, _ = select.select([master], [], [], 0.5)
        if ready:
            buffer += os.read(master, 4096)
        while len(buffer) >= 2:
            if buffer[0] != ESC:
                buffer = buffer[1:]
            elif buffer[1] == IDENTITY:
                buffer = buffer[2:]
                os.write(master, bytes([ESC, IDENTITY, MODEL]))
            elif buffer[1] == WRITE:
                written, index = [], 2
                # A byte that is ESC comes twice.
                while len(written) < STATUS_CELLS + COLUMNS and index < len(buffer):
                    if buffer[index] == ESC:
                        if index + 1 >= len(buffer):
                            break
                        index += 1
                    written.append(buffer[index])
                    index += 1
                if len(written) < STATUS_CELLS + COLUMNS:
                    break
                buffer = buffer[index:]
                cells = [sum(1 << dot for dot, bit in enumerate(DOT_BITS) if byte & bit)
                         for byte in written[STATUS_CELLS:]]
                with open(cells_file, "a") as f:
                    f.write(" ".join(map(str, cells)) + "\n")
            else:
                buffer = buffer[1:]


if __name__ == "__main__":
    main()
