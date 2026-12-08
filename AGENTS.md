# Rules for AI assistants working on Sona

This file is for every AI helper that works on Sona's code: Claude Code,
Codex, Gemini, Antigravity, and any other. CLAUDE.md and GEMINI.md in this
folder point here, so there is one set of rules for all of them. When you
learn a lesson the hard way, add it here (by pull request), so that every
helper of every developer learns it too.

## First: the rules for any Sona computer

Read and follow ai-rules/on-a-sona-computer.md before anything else. On a
Sona computer it is already loaded for you. It says how not to break the
screen reader of the person you work with, and how to fix it if you do.

## Who Sona is for

Sona is a Linux, built on NixOS, for blind people. Its developers use
screen readers too. Speech and keyboard access are the product: a change
that looks finished but is not read aloud is not finished.

## How changes go in

- Never push to main. Work on a branch, in a git worktree of your own
  (git worktree add), not in the person's main checkout.
- Changes go up as pull requests to main. Never merge one unless the
  owner (Chase) has said "merge" for it. Never force push, never delete
  someone else's branch.
- Name pull requests in plain English for what a user notices, and refer
  to them by name, not only by number.
- Every change a user can notice gets a plain-English entry at the top of
  WHATS-NEW.txt, under the heading for the day, newest first. Say what it
  is and how to turn it off or change it. When two branches both add
  entries, keep both sets under the one heading.
- Update README.txt when keys, programs or behaviour change.
- Never change a choice a user already made, in an update (their sound
  pack, their screen reader, a switch they turned off). New things are
  offered, not forced.
- Ask before big changes that reach every Sona user (swapping a part of
  the desktop, removing a feature or a program).
- Do not change servers you were not given (Sona's help desk relay and
  download servers belong to other people). Never run assist/server-setup
  anywhere real. Never upload install discs unless asked.
- Never commit secrets, keys or personal details.

## Before you call something done

Run these from inside your worktree:

- One Python file:
  nix shell --inputs-from . nixpkgs#python3Packages.pyflakes -c pyflakes FILE
- The checks every pull request must pass:
  nix build --no-link .#checks.x86_64-linux.programs .#checks.x86_64-linux.hardware .#checks.x86_64-linux.installer
- That a whole system and the install disc still evaluate:
  nix eval --raw .#sona-system.drvPath
  nix eval --raw .#nixosConfigurations.sona-iso.config.system.build.toplevel.drvPath
- For changes to startup, the desktop, keys or speech, the big test: a
  whole Sona in a hidden virtual machine that must reach the desktop and
  speak. Unset DISPLAY and WAYLAND_DISPLAY first.
  nix build -L --no-link .#sona-vm-test
  nix build -L --no-link .#sona-desktop-keys-test
- Windows are tested on a private Xvfb display with stand-ins for every
  command that would change something, never on the real display.
- Stand-ins on PATH are not enough for Sona Manager (sona-tools/sona): it
  puts /run/wrappers/bin and /run/current-system/sw/bin first on its own
  PATH when it starts, so it finds the real sudo, pactl and systemctl.
  On December 8, 2026 a window test pressed a button that ran the real
  "sudo sona ..." and rebuilt the computer. Cover the real programs in a
  private view of the files instead (bubblewrap: --ro-bind STAND-IN
  "$(readlink -f /run/wrappers/bin/sudo)", and the same for each program
  in /run/current-system/sw/bin), and check inside that the real paths
  now are the stand-ins before the window starts.

Say plainly in the pull request what was tested and what was not (real
hardware, a real screen reader, a real account).

## Keys

Before giving a key to anything, check that Linda, Orca and the Sona
desktop do not already use it (Linda's own gestures, sona-desktop.nix,
checks/desktop-keys-test.py). Control+Alt with the arrow keys belongs to
the screen reader (tables).
