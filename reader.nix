# reader.nix: sona-reader, which starts the screen reader each person chose.
#
# Sona's usual screen reader is Linda. Someone who would rather use Orca can
# choose it in Sona Manager's Speech category, with "sona-reader use orca",
# or switch at once with Control+Alt+Shift+S. Each person on the computer
# has their own choice, kept as one word in ~/.config/sona/reader.
# (Orca was taken out of Sona on December 6, 2026, and came back as a
# choice on December 8.)
#
#     sona-reader start      at login: start the chosen screen reader
#     sona-reader restart    Control+Alt+N: start it again
#     sona-reader switch     Control+Alt+Shift+S: Linda to Orca, or back
#     sona-reader use NAME   change to linda or orca, now and from now on
#     sona-reader guard      keeps the accessibility bus alive (below)
#     sona-reader            say which one is chosen
#
# The rule that matters most: nobody is left with a silent computer. With
# no choice made, or a choice this doesn't know, Linda starts exactly as it
# always has. If another screen reader was chosen and it doesn't come up,
# Linda is started in its place and says so.
#
# The guard. Every screen reader hears the programs through the
# accessibility bus (at-spi). If that bus dies, or its socket file is
# deleted, every program goes silent and nothing says why. "sona-reader
# guard" runs for the whole session (sona-session starts it) and every
# five seconds asks the session bus where the accessibility bus is, and
# that bus whether it answers. Two failures in a row: the bus is started
# again, and so is the screen reader, if one was running, and spd-say
# (which needs no screen reader) says so aloud. It leaves alone
# a screen reader that is starting or switching (they hold the same lock),
# and only ever looks at the bus, never at whether a screen reader runs.

{
  lib,
  writeShellApplication,
  coreutils,
  procps,
  util-linux,
  speechd,
  dbus,
  orca,
  withOrca ? true,
}:

writeShellApplication {
  name = "sona-reader";
  # Linda itself comes from the system (sona.nix installs it), so that this
  # always starts the same Linda as everything else. systemctl and xprop
  # come from the system too.
  runtimeInputs = [ coreutils procps util-linux speechd dbus ] ++ lib.optional withOrca orca;
  text = ''
    file="''${XDG_CONFIG_HOME:-$HOME/.config}/sona/reader"
    me=$(id -u)
    # One lock for everything that starts or stops a screen reader, so a
    # second key press, or the guard, never gets in the middle of one.
    lock="''${XDG_RUNTIME_DIR:-/tmp}/sona-reader-$me.lock"

    say_log() {
      echo "sona-reader: $*" >&2
      logger -t sona-reader -- "$*" 2>/dev/null || true
    }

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

    other_of() {
      case "$1" in
        orca) echo linda ;;
        *) echo orca ;;
      esac
    }

    keep() {
      mkdir -p "$(dirname "$file")"
      echo "$1" > "$file"
    }

    running() {
      case "$1" in
        orca) pgrep -u "$me" -x orca >/dev/null 2>&1 ;;
        *) timeout 10 linda -k >/dev/null 2>&1 ;;
      esac
    }

    # Start one, and leave it running after this program ends. (9>&- so
    # the screen reader doesn't keep the lock held for good.)
    begin() {
      case "$1" in
        orca) setsid orca --replace >/dev/null 2>&1 9>&- & ;;
        *) setsid linda >/dev/null 2>&1 9>&- & ;;
      esac
    }

    end() {
      case "$1" in
        orca)
          # Orca's own way first: its D-Bus Quit. Then the polite signal
          # it shuts down cleanly on, and only at the very end the hard one.
          timeout 5 dbus-send --session --print-reply --reply-timeout=3000 \
            --dest=org.gnome.Orca1.Service /org/gnome/Orca1/Service \
            org.gnome.Orca1.Service.Quit >/dev/null 2>&1 || true
          for _ in $(seq 20); do running orca || return 0; sleep 0.25; done
          pkill -TERM -u "$me" -x orca >/dev/null 2>&1 || true
          for _ in $(seq 20); do running orca || return 0; sleep 0.25; done
          pkill -KILL -u "$me" -x orca >/dev/null 2>&1 || true
          ;;
        *) timeout 15 linda -q >/dev/null 2>&1 9>&- || true ;;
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
    # Linda and say so. Returns 1 when Linda had to step in. (Linda is
    # waited for too, for at most half a minute, so that the lock is held
    # until it is up: a second key press then can't start Orca beside a
    # Linda that is still starting.)
    begin_safely() {
      if [ "$1" = linda ]; then
        begin linda
        for _ in $(seq 60); do running linda && break; sleep 0.5; done
        return 0
      fi
      begin "$1"
      if came_up "$1"; then
        return 0
      fi
      end "$1"
      begin linda
      sleep 6
      timeout 20 spd-say -w -- "$(name_of "$1") did not start, so Linda was started." >/dev/null 2>&1 9>&- || true
      return 1
    }

    # The one running now, if any: Orca first, because Linda's own check is
    # the slower one.
    now_running() {
      if running orca; then echo orca
      elif running linda; then echo linda
      fi
    }

    # ----- the guard -----

    # Where the session bus says the accessibility bus is. (Asking also
    # starts it, if it isn't running.)
    a11y_address() {
      timeout 5 dbus-send --session --print-reply=literal --reply-timeout=4000 \
        --dest=org.a11y.Bus /org/a11y/bus org.a11y.Bus.GetAddress 2>/dev/null \
        | tr -d '[:space:]'
    }

    # Whether that bus is really there: its socket file exists (when it has
    # one), and it answers.
    a11y_answers() {
      local addr="$1" path
      [ -n "$addr" ] || return 1
      case "$addr" in
        *path=*)
          path=''${addr#*path=}
          path=''${path%%,*}
          [ -S "$path" ] || return 1
          ;;
      esac
      # (Hello is the first thing every program says to a bus; dbus-send
      # doesn't say it by itself on a bus given by its address.)
      timeout 5 dbus-send --address="$addr" --print-reply --reply-timeout=4000 \
        --dest=org.freedesktop.DBus /org/freedesktop/DBus \
        org.freedesktop.DBus.Hello >/dev/null 2>&1
    }

    # The desktop is still there (at log out the bus goes away first, and
    # that is no reason to start anything).
    desktop_alive() {
      [ -n "''${DISPLAY:-}" ] && timeout 5 xprop -root _NET_SUPPORTING_WM_CHECK >/dev/null 2>&1
    }

    # The screen reader again, after the bus came back. Called with the
    # lock held.
    reader_again() {
      local which="$1"
      end "$which"
      # Said while no screen reader runs, so it is heard on its own.
      timeout 15 spd-say -w -- "The accessibility bus had stopped. It is started again, and so is $(name_of "$which")." >/dev/null 2>&1 9>&- || true
      begin_safely "$which" || true
    }

    guard() {
      local every="''${SONA_GUARD_EVERY:-5}" fails=0 good="" addr which
      exec 9>"$lock"
      while sleep "$every"; do
        # A screen reader is starting, stopping or switching: not now.
        if ! flock -n 9; then
          fails=0
          continue
        fi
        addr=$(a11y_address)
        if a11y_answers "$addr"; then
          if [ -n "$good" ] && [ "$addr" != "$good" ]; then
            # The bus was started again by something else (it died and
            # was started anew). The screen reader still listens to the
            # old one, so it hears nothing: start it again.
            which=$(now_running)
            say_log "The accessibility bus moved ($good to $addr)."
            if [ -n "$which" ]; then
              say_log "$(name_of "$which") is started again to hear the new one."
              reader_again "$which"
            fi
          fi
          good=$addr
          fails=0
          flock -u 9
          continue
        fi
        fails=$((fails + 1))
        if [ "$fails" -lt 2 ] || ! desktop_alive; then
          flock -u 9
          continue
        fi
        which=$(now_running)
        say_log "The accessibility bus does not answer (''${addr:-no address}). Starting it again."
        systemctl --user restart at-spi-dbus-bus.service >/dev/null 2>&1 \
          || say_log "systemctl could not restart at-spi-dbus-bus.service."
        good=""
        for _ in $(seq 20); do
          addr=$(a11y_address)
          if a11y_answers "$addr"; then good=$addr; break; fi
          sleep 0.5
        done
        if [ -z "$good" ]; then
          say_log "The accessibility bus did not come back."
          timeout 15 spd-say -w -- "The accessibility bus has stopped, and could not be started again. Screen readers cannot read programs now. Logging out and in again should help." >/dev/null 2>&1 9>&- || true
        elif [ -n "$which" ]; then
          say_log "The accessibility bus is back ($good). $(name_of "$which") is started again."
          reader_again "$which"
        else
          say_log "The accessibility bus is back ($good). No screen reader was running."
        fi
        fails=0
        flock -u 9
        # A little time for everything to settle before looking again.
        sleep 25
      done
    }

    case "''${1:-}" in
      start|restart)
        exec 9>"$lock"
        flock -w 60 9 || true
        reader=$(chosen)
        if [ "$reader" = linda ]; then
          # Never two talking at once: an Orca still running goes first.
          if running orca; then end orca; fi
          # Exactly what Sona has always done: Linda starts, or starts again.
          exec 9>&-
          exec linda
        fi
        # Linda may be running in Orca's place (it stepped in once).
        if running linda; then end linda; fi
        begin_safely "$reader" || exit 1
        ;;
      switch)
        exec 9>"$lock"
        # A press while a screen reader is still starting, stopping or
        # switching is let go (a second press must not switch straight
        # back), but never in silence.
        if ! flock -w 2 9; then
          timeout 10 spd-say -- "One moment: the screen reader is still starting. Press again when it talks." >/dev/null 2>&1 9>&- || true
          exit 0
        fi
        was=$(now_running)
        [ -n "$was" ] || was=$(chosen)
        want=$(other_of "$was")${lib.optionalString (!withOrca) ''

if [ "$want" = orca ]; then
  timeout 15 spd-say -w -- "Orca is not installed. You can put it back in Sona Manager, Installed Programs." >/dev/null 2>&1 9>&- || true
  exit 0
fi''}
        for one in linda orca; do
          if running "$one"; then end "$one"; fi
        done
        # No screen reader is running now, so this is heard on its own.
        timeout 15 spd-say -w -- "Switching to $(name_of "$want")." >/dev/null 2>&1 9>&- || true
        if begin_safely "$want"; then
          keep "$want"
          say_log "Switched to $(name_of "$want")."
        else
          keep linda
          say_log "$(name_of "$want") did not start; Linda was started."
          exit 1
        fi
        ;;
      use)
        want="''${2:-}"
        case "$want" in
          linda|orca) ;;
          *) echo "Say linda or orca, for example: sona-reader use orca"; exit 2 ;;
        esac${lib.optionalString (!withOrca) ''

if [ "$want" = orca ]; then
  echo "Orca is not installed. You can put it back in Sona Manager, Installed Programs."
  exit 1
fi''}
        exec 9>"$lock"
        flock -w 60 9 || true
        was=$(chosen)
        if [ "$want" = "$was" ] && running "$want"; then
          echo "$(name_of "$want") is already your screen reader."
          exit 0
        fi
        # The new one is started before the choice is kept, so a screen
        # reader that doesn't work is never what starts at the next login.
        for other in linda orca; do
          if [ "$other" != "$want" ] && running "$other"; then end "$other"; fi
        done
        if begin_safely "$want"; then
          keep "$want"
          echo "$(name_of "$want") is now your screen reader. It starts when you log in."
        else
          echo "$(name_of "$want") did not start, so Linda was started and stays your screen reader."
          exit 1
        fi
        ;;
      guard)
        guard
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
        echo "sona-reader start, restart, switch, use linda, use orca, guard, or nothing to say which is chosen."
        exit 2
        ;;
    esac
  '';
}
