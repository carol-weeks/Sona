# Says what the installer (Calamares) is doing, so it isn't silent after
# Install is pressed. Runs on the live ISO as a system service.
#
# Calamares writes a log as it works: a "Starting job" line for each step
# (partitioning, formatting, installing), and Sona's patch to the installer
# adds "SONA-SAY:" lines with the percentage while Sona is installed. This
# reads that log and says each step once, through speech-dispatcher, as the
# live session's user, queued behind whatever Linda is saying.
#
#   sona-install-speech USER [LOG...]
#   sona-install-speech --test      reads sample lines, prints what it says
import os
import re
import subprocess
import sys
import time

LOG = "/root/.cache/calamares/session.log"

JOB = re.compile(r'Starting (?:job|EMERGENCY JOB)\s+"?(.*?)"?\s*\(\s*\d+\s*/\s*\d+\s*\)')
SAY = re.compile(r"SONA-SAY: (.*)$")

# Calamares' own step names are long and full of disk names, so each is
# said as one of a few plain phrases. Steps not listed here are not said.
STEPS = [
    ("unmount", "Finishing up."),
    ("clear mounts", "Preparing the disk."),
    ("partition table", "Partitioning the disk."),
    ("create new", "Partitioning the disk."),
    ("delete partition", "Partitioning the disk."),
    ("resize", "Partitioning the disk."),
    ("format", "Formatting the disk."),
    ("encrypt", "Setting up encryption."),
    ("luks", "Setting up encryption."),
    ("mount", "Getting the disk ready."),
    ("nixos", "Installing Sona. This takes a while. Progress will be said as it goes."),
]


def phrase(line):
    """What to say for one log line, or None."""
    m = SAY.search(line)
    if m:
        return m.group(1).strip().strip('"')
    m = JOB.search(line)
    if m:
        name = m.group(1).lower()
        for key, said in STEPS:
            if key in name:
                return said
    return None


class Speaker:
    def __init__(self, user):
        self.user = user
        self.last = None

    def say(self, text):
        # The same phrase twice in a row (several partitioning steps) is said
        # once.
        if text == self.last:
            return
        self.last = text
        if self.user is None:
            print(text)
            return
        try:
            uid = int(subprocess.check_output(["id", "-u", self.user]).strip())
            subprocess.run(
                ["runuser", "-u", self.user, "--", "env",
                 f"XDG_RUNTIME_DIR=/run/user/{uid}",
                 "spd-say", "-P", "message", text],
                timeout=15, check=False)
        except Exception as e:  # never stop over one failed sentence
            print(f"could not say {text!r}: {e}", file=sys.stderr)


class Follower:
    """New lines of one log, from its start, waiting for it to exist and
    starting over if Calamares replaces it."""

    def __init__(self, path):
        self.path, self.f, self.inode = path, None, None

    def lines(self):
        try:
            st = os.stat(self.path)
        except FileNotFoundError:
            return []
        if self.f is None or st.st_ino != self.inode or st.st_size < self.f.tell():
            if self.f:
                self.f.close()
            self.f = open(self.path, errors="replace")
            self.inode = st.st_ino
        out = []
        while True:
            line = self.f.readline()
            if not line.endswith("\n"):
                # A line still being written: read it again next time.
                self.f.seek(self.f.tell() - len(line.encode(errors="replace")))
                return out
            out.append(line)


SAMPLE = '''\
11:05:01 [6]: void Calamares::JobThread::run()
    .. Starting job "Clear mounts for partitioning operations on /dev/vda" ( 1 / 9 )
    .. Starting job "Create new GPT partition table on /dev/vda" ( 2 / 9 )
    .. Starting job "Create new 1024MiB partition on /dev/vda" ( 3 / 9 )
    .. Starting job "Format partition sda1 (fat32, 1024MiB)" ( 4 / 9 )
    .. Starting job "Mounting partitions" ( 5 / 9 )
    .. Starting job "Installing NixOS" ( 6 / 9 )
11:06:00 [6]: Python: SONA-SAY: Installing Sona, 10 percent.
11:09:00 [6]: Python: SONA-SAY: Installing Sona, 20 percent.
11:30:00 [6]: Python: SONA-SAY: Sona is installed.
    .. Starting job "Unmounting file systems." ( 9 / 9 )
'''


def main():
    if sys.argv[1:] == ["--test"]:
        s = Speaker(None)
        for line in SAMPLE.splitlines():
            p = phrase(line)
            if p:
                s.say(p)
        return
    user = sys.argv[1]
    # The installer's log: the live user's when it opens by itself, root's
    # when it is started from the menu (pkexec).
    paths = sys.argv[2:] or [os.path.expanduser(f"~{user}") + "/.cache/calamares/session.log", LOG]
    s = Speaker(user)
    followers = [Follower(p) for p in paths]
    while True:
        for fol in followers:
            for line in fol.lines():
                p = phrase(line)
                if p:
                    s.say(p)
        time.sleep(0.5)


if __name__ == "__main__":
    main()
