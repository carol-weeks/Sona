# dictate.nix: sona-dictate, talking instead of typing.
#
# Press Control+Shift+D, talk, and press Control+Shift+D again. What you said is
# typed into the window you are in, and also put on the clipboard, and
# read back to you so you can check it. A short
# sound plays when it starts listening, when it stops, and when the text has
# been typed (or an error sound if it heard nothing).
#
# It uses Whisper (whisper.cpp), which runs on the computer itself: nothing
# you say is sent anywhere. The first time, it downloads Whisper's "small
# English" model (about 190 MB) to ~/.local/share/sona-dictate.

{
  writeShellApplication,
  whisper-cpp,
  pipewire,
  pulseaudio,
  xdotool,
  xclip,
  coreutils,
  gnused,
  curl,
  libnotify,
  speechd,
  util-linux,
  xset,
  runCommand,
  sox,
  sound-theme-freedesktop,
}:

let
  # The dictation sounds: plain, steady beeps at full loudness, made here so
  # they are easy to tell apart and easy to hear over speech.
  #   start   two beeps going up     listening
  #   stop    two beeps going down   stopped listening, working it out
  #   typed   three beeps going up   the text has been typed
  #   error   two low beeps          heard nothing, or something went wrong
  #   notice  one long beep          downloading the speech model
  # Each word after the file name is pitch:seconds; pitch 0 is a silence.
  sounds = runCommand "sona-dictate-sounds" { nativeBuildInputs = [ sox ]; } ''
    mkdir -p $out
    tone() {
      file=$1; shift; parts=""; i=0
      for p in "$@"; do
        f=''${p%%:*}; t=''${p##*:}
        if [ "$f" = 0 ]; then
          sox -n -r 48000 -c 2 p$i.wav trim 0 "$t"
        else
          sox -n -r 48000 -c 2 p$i.wav synth "$t" sine "$f" synth "$t" sine mix "$((f * 2))" \
            fade q 0.005 "$t" 0.012
        fi
        parts="$parts p$i.wav"; i=$((i + 1))
      done
      # shellcheck disable=SC2086
      sox $parts "$file" norm -1
      rm -f p*.wav
    }
    tone $out/start.wav 880:0.09 0:0.03 1320:0.14
    tone $out/stop.wav 1320:0.09 0:0.03 880:0.14
    tone $out/typed.wav 1047:0.08 0:0.02 1319:0.08 0:0.02 1568:0.18
    tone $out/error.wav 330:0.16 0:0.07 247:0.3
    tone $out/notice.wav 660:0.3
  '';
in
writeShellApplication {
  name = "sona-dictate";
  runtimeInputs = [ whisper-cpp pipewire pulseaudio xdotool xclip coreutils gnused curl libnotify speechd util-linux xset ];
  text = ''
    model_name="small.en-q5_1"
    dir="''${XDG_DATA_HOME:-$HOME/.local/share}/sona-dictate"
    model="$dir/ggml-$model_name.bin"
    run="''${XDG_RUNTIME_DIR:-/tmp}/sona-dictate"
    sounds=${sounds}
    soft=${sound-theme-freedesktop}/share/sounds/freedesktop/stereo
    # Which sounds, and how loud. Chosen in Sona Manager's Speech category,
    # and kept in two small files:
    #   ~/.config/sona/dictate-sounds   beeps (the usual), soft or off
    #   ~/.config/sona/dictate-volume   100 (the usual), 50 or 25
    # "soft" is the gentler set dictation started with.
    kind=$(cat "$HOME/.config/sona/dictate-sounds" 2>/dev/null || true)
    loud=$(cat "$HOME/.config/sona/dictate-volume" 2>/dev/null || true)
    [[ "$loud" =~ ^[0-9]+$ ]] && [ "$loud" -ge 1 ] && [ "$loud" -le 100 ] || loud=100
    # 9>&- : programs left running in the background must not keep the
    # lock below.
    say() {
      local file
      case "$kind" in
        off) return 0 ;;
        soft)
          case "$1" in
            start) file=service-login ;;
            stop) file=service-logout ;;
            typed) file=complete ;;
            error) file=dialog-warning ;;
            *) file=message ;;
          esac
          file="$soft/$file.oga" ;;
        *) file="$sounds/$1.wav" ;;
      esac
      paplay --volume=$((65536 * loud / 100)) "$file" 2>/dev/null 9>&- &
    }

    mkdir -p "$run"

    # Holding Control+Shift+D down repeats the key many times a second, and
    # every repeat starts this program again. The keyboard waits a moment
    # (the repeat delay, half a second unless changed in Keyboard
    # settings) before the first repeat, then repeats quickly. So a press
    # that comes sooner than the repeat delay plus a quarter second after
    # the one before is a repeat, not a new press: ignore it. The presses
    # take turns writing down their time (lock 8), so that of a burst of
    # presses arriving together, the first counts.
    delay=$(xset q 2>/dev/null | sed -n 's/.*auto repeat delay: *\([0-9][0-9]*\).*/\1/p' || true)
    [[ "$delay" =~ ^[0-9]+$ ]] || delay=500
    window=$(( (delay + 250) * 1000000 ))
    exec 8>"$run/press-lock"
    flock 8
    now=$(date +%s%N)
    last=$(cat "$run/last-press" 2>/dev/null || true)
    echo "$now" > "$run/last-press"
    exec 8>&-
    if [[ "$last" =~ ^[0-9]+$ ]] && [ $((now - last)) -lt "$window" ]; then
      exit 0
    fi

    # Only one copy at a time: two copies at once lose track of the
    # recording and leave it running. A press while another is still at
    # work (writing down what was said) is ignored.
    exec 9>"$run/lock"
    flock -n 9 || exit 0
    # A model file much smaller than it should be is a download that was
    # cut off (the whole model is about 190 MB). Remove it, so it is
    # fetched again; otherwise dictation would fail on it for ever.
    if [ -f "$model" ] && [ "$(stat -c %s "$model")" -lt 150000000 ]; then
      rm -f "$model"
    fi
    if [ ! -f "$model" ]; then
      notify-send "Dictation" "Downloading the speech model (about 190 MB). This happens once." || true
      say notice
      # Download into a folder of its own and move the file into place
      # only when it is whole, so a download that is cut off (no internet,
      # logging out) leaves nothing behind that looks like the model.
      rm -rf "$dir/.download"
      mkdir -p "$dir/.download"
      if (cd "$dir/.download" && whisper-cpp-download-ggml-model "$model_name" . >/dev/null 2>&1) \
          && [ -s "$dir/.download/ggml-$model_name.bin" ]; then
        mv "$dir/.download/ggml-$model_name.bin" "$model"
        rm -rf "$dir/.download"
      else
        rm -rf "$dir/.download"
        say error
        notify-send "Dictation" "Couldn't download the speech model. Is the internet connected?" || true
        exit 1
      fi
    fi

    # True if this is a recording of ours that is still running. The
    # number alone isn't enough: after a recording dies by itself, another
    # program can get the same number, and must not be stopped.
    recording() {
      [ -n "$1" ] && [ "$(cat "/proc/$1/comm" 2>/dev/null || true)" = pw-record ]
    }

    pid=$(cat "$run/pid" 2>/dev/null || true)
    if recording "$pid"; then
      # Second press: stop listening, write down what was said, type it.
      kill -INT "$pid" 2>/dev/null || true
      # A recording stopped just as it starts can miss the request: after
      # two seconds, stop it firmly, and after two more, by force. The
      # wait always ends, so dictation can't get stuck here.
      for _ in $(seq 40); do recording "$pid" || break; sleep 0.05; done
      recording "$pid" && kill -TERM "$pid" 2>/dev/null || true
      for _ in $(seq 40); do recording "$pid" || break; sleep 0.05; done
      recording "$pid" && kill -KILL "$pid" 2>/dev/null || true
      rm -f "$run/pid"
      say stop
      text=$(whisper-cli -m "$model" -f "$run/speech.wav" -nt -np -t "$(nproc)" 2>/dev/null \
        | tr '\n' ' ' \
        | sed -e 's/\[[^]]*\]//g' -e 's/([^)]*)//g' \
              -e 's/  */ /g' -e 's/^ //' -e 's/ $//') || text=""
      rm -f "$run/speech.wav"
      if [ -z "$text" ]; then
        say error
        exit 0
      fi
      printf '%s' "$text" | xclip -selection clipboard 9>&-
      xdotool type --clearmodifiers --delay 6 -- "$text"
      say typed
      # The work is done: let go of the lock, so the next dictation can
      # start during the read-back.
      exec 9>&-
      # Read back what was typed, so you can check it. To switch this off,
      # create the file ~/.config/sona/dictate-quiet.
      if [ ! -e "$HOME/.config/sona/dictate-quiet" ]; then
        sleep 0.3
        spd-say -P important -C -w -- "Typed: $text" >/dev/null 2>&1 || true
      fi
    else
      # First press: start listening.
      rm -f "$run/speech.wav"
      pw-record --rate 16000 --channels 1 --format s16 "$run/speech.wav" 9>&- &
      rec=$!
      echo "$rec" > "$run/pid"
      say start
      # Never listen for more than ten minutes. A press by accident would
      # otherwise leave the microphone recording for hours. If this
      # recording is still the one running then, stop it and say so.
      (
        sleep 600
        if [ "$(cat "$run/pid" 2>/dev/null || true)" = "$rec" ] && recording "$rec"; then
          kill -INT "$rec" 2>/dev/null || true
          rm -f "$run/pid" "$run/speech.wav"
          say error
          spd-say -P important -- "Dictation stopped listening after ten minutes." >/dev/null 2>&1 || true
        fi
      ) 9>&- >/dev/null 2>&1 &
    fi
  '';
}
