#!/usr/bin/env python3
"""checks/window-look.py: what a screen reader finds in a window, for
checks/studio-keys-test.py.

Runs inside the test's virtual machine only, beside the screen reader. It
asks the accessibility bus the questions a screen reader asks, and
changes nothing.

    window-look.py focus PROGRAM       where the keyboard is in the program:
                                       "ROLE | NAME | PARENT ROLE | PARENT NAME"
    window-look.py text PROGRAM NAME   the words in a part of the program's
                                       window, by the name the screen reader
                                       knows the part by (Messages)

PROGRAM is part of the program's name (sona-studio). The roles are named
as the accessibility bus names them: Linda searches a "list item" inside a
"list box" by first letter, and leaves one inside a "list" alone.
"""

import sys


def nodes(program):
    """Every part of every window of the program, the windows' own first."""
    import pyatspi
    for app in pyatspi.Registry.getDesktop(0):
        if app is None or program not in (app.name or ""):
            continue
        todo = [app]
        while todo:
            node = todo.pop(0)
            try:
                yield node
                todo.extend(child for child in node if child is not None)
            except Exception:  # noqa: BLE001  (a part that went away meanwhile)
                continue


def focus(program):
    import pyatspi
    for node in nodes(program):
        try:
            if not node.getState().contains(pyatspi.STATE_FOCUSED):
                continue
            parent = node.parent
            return " | ".join([node.getRoleName(), node.name or "",
                               parent.getRoleName() if parent else "", (parent.name or "") if parent else ""])
        except Exception:  # noqa: BLE001
            continue
    return None


def text(program, name):
    for node in nodes(program):
        try:
            # The box of words itself: the frame around it and the label
            # above it (a tab's name) often have the same name.
            if (node.name or "") != name or node.getRoleName() != "text":
                continue
            return node.queryText().getText(0, -1)
        except Exception:  # noqa: BLE001
            continue
    return None


if __name__ == "__main__":
    if sys.argv[1:2] == ["focus"] and len(sys.argv) == 3:
        found = focus(sys.argv[2])
    elif sys.argv[1:2] == ["text"] and len(sys.argv) == 4:
        found = text(sys.argv[2], sys.argv[3])
    else:
        print(__doc__)
        sys.exit(2)
    print(found if found is not None else "")
    sys.exit(0 if found is not None else 1)
