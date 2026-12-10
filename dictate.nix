# dictate.nix: sona-dictate, talking instead of typing.
#
# Press Alt+Shift+D, talk, and press Alt+Shift+D again. What you said is
# typed into the window you are in, and also put on the clipboard, and
# read back to you so you can check it. A short
# sound plays when it starts listening, when it stops, and when the text has
# been typed (or an error sound if it heard nothing).
#
# It uses Whisper (whisper.cpp), which runs on the computer itself: nothing
# you say is sent anywhere. The first time, it downloads Whisper's "small
# English" model (about 190 MB) to ~/.local/share/sona-dictate.
#
# To be quick (dictate-worker.py says how):
#   - What was said is written down while it is being said, a piece at
#     every pause, so after the second press only the last piece is left.
#   - The graphics card does the work when it is faster than the
#     processor: NVIDIA, AMD and Intel alike, through Vulkan. This is tried
#     once, in the background, and remembered; the processor is used when
#     there is no card, the card is slower, or the card fails.
#   - A card that is fast enough also gets a more accurate model (Whisper
#     "large v3 turbo", about 550 MB), fetched once in the background. The
#     file ~/.config/sona/dictate-model with the word "small" in it keeps
#     the small model.

{
  writeShellApplication,
  whisper-cpp,
  whisper-cpp-vulkan,
  python3,
  espeak-ng,
  pipewire,
  pulseaudio,
  xdotool,
  xclip,
  coreutils,
  gnused,
  gnugrep,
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

  # A short sentence with known words, for trying the graphics card.
  probe = runCommand "sona-dictate-probe.wav" { nativeBuildInputs = [ espeak-ng sox ]; } ''
    espeak-ng -s 160 -v en-us -w raw.wav "The quick brown fox jumps over the lazy dog."
    sox raw.wav -r 16000 -c 1 -b 16 $out
  '';
in
writeShellApplication {
  name = "sona-dictate";
  runtimeInputs = [ whisper-cpp python3 pipewire pulseaudio xdotool xclip coreutils gnused gnugrep curl libnotify speechd util-linux xset ];
  text = ''
    model_name="small.en-q5_1"
    dir="''${XDG_DATA_HOME:-$HOME/.local/share}/sona-dictate"
    model="$dir/ggml-$model_name.bin"
    run="''${XDG_RUNTIME_DIR:-/tmp}/sona-dictate"
    sounds=${sounds}
    # Whisper for the processor, and Whisper for any graphics card
    # (Vulkan). The second is used only once it has shown it works here.
    cpu_whisper=${whisper-cpp}/bin/whisper-cli
    gpu_whisper=${whisper-cpp-vulkan}/bin/whisper-cli
    worker=${./dictate-worker.py}
    choice="''${XDG_CACHE_HOME:-$HOME/.cache}/sona-dictate/graphics"
    small_only=()
    [ "$(cat "$HOME/.config/sona/dictate-model" 2>/dev/null || true)" = small ] && small_only=(--small-only)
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
      # April 1st: a cow's moo instead (sound-packs/april/SOURCES.txt).
      # SONA_MOO_DATE (month-day) pretends another date, for tests.
      if [ "''${SONA_MOO_DATE:-$(date +%m-%d)}" = 04-01 ]; then
        local d moos dirs
        IFS=: read -ra dirs <<< "''${XDG_DATA_HOME:-$HOME/.local/share}:''${XDG_DATA_DIRS:-/run/current-system/sw/share}"
        for d in "''${dirs[@]}"; do
          moos=("$d"/sounds/sona-april/moos/*.oga)
          if [ -e "''${moos[0]}" ]; then
            file=''${moos[RANDOM % ''${#moos[@]}]}
            break
          fi
        done
      fi
      paplay --volume=$((65536 * loud / 100)) "$file" 2>/dev/null 9>&- &
    }

    mkdir -p "$run"

    # Holding Alt+Shift+D down repeats the key many times a second, and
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
    # The same for the part that writes down while listening.
    writing() {
      local c
      [ -n "$1" ] && c=$(tr '\0' ' ' < "/proc/$1/cmdline" 2>/dev/null) && [[ "$c" == *"$worker listen"* ]]
    }
    worker_args=(--cpu "$cpu_whisper" --gpu "$gpu_whisper" --model "$model" --dir "$dir"
      --choice "$choice" --threads "$(nproc)" "''${small_only[@]}")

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
      # Most of it has been written down while listening; tell that part
      # the recording is over, and wait for the rest.
      text=""
      done_ok=""
      work=$(cat "$run/worker" 2>/dev/null || true)
      if writing "$work"; then
        touch "$run/finish"
        for _ in $(seq 30000); do
          [ -e "$run/text" ] && break
          writing "$work" || break
          sleep 0.02
        done
        if [ -e "$run/text" ]; then
          text=$(cat "$run/text")
          done_ok=1
        else
          kill "$work" 2>/dev/null || true
        fi
      fi
      # If that part is not there or failed, write it all down here, as
      # dictation always did.
      if [ -z "$done_ok" ]; then
        text=$("$cpu_whisper" -m "$model" -f "$run/speech.wav" -nt -np -t "$(nproc)" 2>/dev/null) || text=""
      fi
      text=$(printf '%s' "$text" \
        | tr '\n\r\t' '   ' \
        | sed -e 's/\[[^]]*\]//g' -e 's/([^)]*)//g' \
              -e 's/  */ /g' -e 's/^ *//' -e 's/ *$//') || text=""
      rm -f "$run/speech.wav" "$run/text" "$run/finish" "$run/worker"
      if [ -z "$text" ]; then
        say error
        exit 0
      fi
      printf '%s' "$text" | xclip -selection clipboard 9>&-
      # Typing letter by letter took 6 thousandths of a second a letter:
      # three seconds for a long paragraph. Plain letters, digits and
      # punctuation go 2 thousandths apart (tried in a terminal and in a
      # text editor: nothing lost). Other characters, such as accented
      # letters, need a key to be set up for each one, and keep the old
      # pace.
      pace=6
      plain() { local LC_ALL=C; [[ "$1" != *[![:print:]]* ]]; }
      plain "$text" && pace=2
      # Two dictations in a row: "...microphone.Can we" lacked the space
      # between them. What is already in the text box can't be known for
      # every program, so the rule is: if the last dictation was typed
      # into this same window less than five minutes ago, and this one
      # starts with a letter, a digit or an opening quote or bracket, it
      # starts with a space. Not into a different window or after a
      # while, so a new, empty box doesn't get a space at the start. (If
      # Enter was pressed between the two, the new line starts with a
      # space; that is the price of the rule.)
      # The window that has the keyboard (getwindowfocus, which works
      # with any window manager or none).
      win=$(xdotool getwindowfocus 2>/dev/null || true)
      now_s=$(date +%s)
      last_win="" last_s=""
      [ -f "$run/last-typed" ] && read -r last_win last_s < "$run/last-typed" || true
      lead=""
      if [ -n "$win" ] && [ "$win" = "''${last_win:-}" ] && [[ "''${last_s:-}" =~ ^[0-9]+$ ]] \
          && [ $((now_s - last_s)) -lt 300 ]; then
        case "''${text:0:1}" in
          [[:alnum:]]|\"|\'|\() lead=" " ;;
        esac
      fi
      xdotool type --clearmodifiers --delay "$pace" -- "$lead$text"
      echo "$win $(date +%s)" > "$run/last-typed"
      say typed
      # The work is done: let go of the lock, so the next dictation can
      # start during the read-back.
      exec 9>&-
      # A graphics card fast enough for the more accurate model: fetch it,
      # once, in the background.
      if [ ''${#small_only[@]} -eq 0 ] && grep -q -x 'big=maybe' "$choice" 2>/dev/null; then
        python3 "$worker" big "''${worker_args[@]}" --wav ${probe} --expect quick,fox,lazy \
          --download ${whisper-cpp}/bin/whisper-cpp-download-ggml-model >/dev/null 2>&1 &
      fi
      # Read back what was typed, so you can check it. To switch this off,
      # create the file ~/.config/sona/dictate-quiet.
      if [ ! -e "$HOME/.config/sona/dictate-quiet" ]; then
        sleep 0.3
        spd-say -P important -C -w -- "Typed: $text" >/dev/null 2>&1 || true
      fi
    else
      # First press: start listening.
      rm -f "$run/speech.wav" "$run/text" "$run/finish" "$run/worker"
      pw-record --rate 16000 --channels 1 --format s16 "$run/speech.wav" 9>&- &
      rec=$!
      echo "$rec" > "$run/pid"
      say start
      # Write down while listening (dictate-worker.py).
      python3 "$worker" listen "''${worker_args[@]}" --wav "$run/speech.wav" --run "$run" \
        --rec "$rec" 9>&- >/dev/null 2>&1 &
      echo "$!" > "$run/worker"
      # Find out once whether the graphics card helps; it is tried while
      # the person talks, and remembered.
      python3 "$worker" probe "''${worker_args[@]}" --wav ${probe} --expect quick,fox,lazy \
        9>&- >/dev/null 2>&1 &
      # Never listen for more than ten minutes. A press by accident would
      # otherwise leave the microphone recording for hours. If this
      # recording is still the one running then, stop it and say so.
      # This watch ends as soon as the recording does; it used to sleep
      # the whole ten minutes after every dictation.
      (
        timeout 600 tail --pid="$rec" -f /dev/null && exit 0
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
