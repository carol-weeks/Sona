# reader.nix: sona-reader, which starts the screen reader each person chose.
#
# Sona's usual screen reader is Linda. Someone who would rather use Orca can
# choose it in Sona Manager's Speech category, or with "sona-reader use
# orca". Each person on the computer has their own choice, kept as one word
# in ~/.config/sona/reader.
#
#     sona-reader start      at login: start the chosen screen reader
#     sona-reader restart    Control+Alt+N: start it again
#     sona-reader use NAME   change to linda or orca, now and from now on
#     sona-reader            say which one is chosen
#
# The rule that matters most: nobody is left with a silent computer. With
# no choice made, or a choice this doesn't know, Linda starts exactly as it
# always has. If another screen reader was chosen and it doesn't come up,
# Linda is started in its place and says so.

{
  writeShellApplication,
  coreutils,
  procps,
  util-linux,
  speechd,
  orca,
}:

writeShellApplication {
  name = "sona-reader";
  # Linda itself comes from the system (sona.nix installs it), so that this
  # always starts the same Linda as everything else.
  runtimeInputs = [ coreutils procps util-linux speechd orca ];
  text = ''
    file="''${XDG_CONFIG_HOME:-$HOME/.config}/sona/reader"
    me=$(id -u)

    # The screen reader chosen: one word in the file. Anything else,
    # or no file, means Linda.
    chosen() {
      local word
      word=$(cat "$file" 2>/dev/null || true)
      case "''${word//[[:space:]]/}" in
        orca) echo orca ;;
        *) echo linda ;;
      esac
    }

    name_of() {
      case "$1" in
        orca) echo Orca ;;
        *) echo Linda ;;
      esac
    }

    running() {
      case "$1" in
        orca) pgrep -u "$me" -x orca >/dev/null 2>&1 ;;
        *) linda -k >/dev/null 2>&1 ;;
      esac
    }

    # Start one, and leave it running after this program ends.
    begin() {
      case "$1" in
        orca) setsid orca --replace >/dev/null 2>&1 & ;;
        *) setsid linda >/dev/null 2>&1 & ;;
      esac
    }

    end() {
      case "$1" in
        orca) pkill -u "$me" -x orca >/dev/null 2>&1 || true ;;
        *) linda -q >/dev/null 2>&1 || true ;;
      esac
      for _ in $(seq 40); do running "$1" || return 0; sleep 0.25; done
      return 0
    }

    # True once it is running, and still running a few seconds later (a
    # screen reader that starts and falls over is not running).
    came_up() {
      for _ in $(seq 60); do
        if running "$1"; then
          sleep 4
          running "$1" && return 0
          return 1
        fi
        sleep 0.5
      done
      return 1
    }

    # Start the one asked for. If it isn't Linda and doesn't come up, start
    # Linda and say so. Returns 1 when Linda had to step in.
    begin_safely() {
      if [ "$1" = linda ]; then
        begin linda
        return 0
      fi
      begin "$1"
      if came_up "$1"; then
        return 0
      fi
      end "$1"
      begin linda
      sleep 6
      spd-say -w -- "$(name_of "$1") did not start, so Linda was started." >/dev/null 2>&1 || true
      return 1
    }

    case "''${1:-}" in
      start|restart)
        reader=$(chosen)
        if [ "$reader" = linda ]; then
          # Exactly what Sona has always done: Linda starts, or starts again.
          exec linda
        fi
        begin_safely "$reader" || exit 1
        ;;
      use)
        want="''${2:-}"
        case "$want" in
          linda|orca) ;;
          *) echo "Say linda or orca, for example: sona-reader use orca"; exit 2 ;;
        esac
        was=$(chosen)
        if [ "$want" = "$was" ] && running "$want"; then
          echo "$(name_of "$want") is already your screen reader."
          exit 0
        fi
        # The new one is started before the choice is kept, so a screen
        # reader that doesn't work is never what starts at the next login.
        for other in linda orca; do
          [ "$other" = "$want" ] || { running "$other" && end "$other"; } || true
        done
        if begin_safely "$want"; then
          mkdir -p "$(dirname "$file")"
          echo "$want" > "$file"
          echo "$(name_of "$want") is now your screen reader. It starts when you log in."
        else
          echo "$(name_of "$want") did not start, so Linda was started and stays your screen reader."
          exit 1
        fi
        ;;
      "")
        reader=$(chosen)
        if running "$reader"; then
          echo "Your screen reader is $(name_of "$reader"). It is running."
        else
          echo "Your screen reader is $(name_of "$reader"). It is not running."
        fi
        ;;
      name)
        chosen
        ;;
      *)
        echo "sona-reader start, restart, use linda, use orca, or nothing to say which is chosen."
        exit 2
        ;;
    esac
  '';
}
