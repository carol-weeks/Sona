# dictate.nix: sona-dictate, talking instead of typing.
#
# Press Control+Alt+V, talk, and press Control+Alt+V again. What you said is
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
  sound-theme-freedesktop,
  speechd,
}:

writeShellApplication {
  name = "sona-dictate";
  runtimeInputs = [ whisper-cpp pipewire pulseaudio xdotool xclip coreutils gnused curl libnotify speechd ];
  text = ''
    model_name="small.en-q5_1"
    dir="''${XDG_DATA_HOME:-$HOME/.local/share}/sona-dictate"
    model="$dir/ggml-$model_name.bin"
    run="''${XDG_RUNTIME_DIR:-/tmp}/sona-dictate"
    sounds=${sound-theme-freedesktop}/share/sounds/freedesktop/stereo
    say() { paplay "$sounds/$1.oga" 2>/dev/null & }

    mkdir -p "$run"
    if [ ! -f "$model" ]; then
      notify-send "Dictation" "Downloading the speech model (about 190 MB). This happens once." || true
      say message
      mkdir -p "$dir"
      (cd "$dir" && whisper-cpp-download-ggml-model "$model_name" . >/dev/null 2>&1) || {
        say dialog-warning
        notify-send "Dictation" "Couldn't download the speech model. Is the internet connected?" || true
        exit 1
      }
    fi

    if [ -f "$run/pid" ] && kill -0 "$(cat "$run/pid")" 2>/dev/null; then
      # Second press: stop listening, write down what was said, type it.
      kill -INT "$(cat "$run/pid")" 2>/dev/null || true
      while kill -0 "$(cat "$run/pid")" 2>/dev/null; do sleep 0.05; done
      rm -f "$run/pid"
      say service-logout
      text=$(whisper-cli -m "$model" -f "$run/speech.wav" -nt -np -t "$(nproc)" 2>/dev/null \
        | tr '\n' ' ' \
        | sed -e 's/\[[^]]*\]//g' -e 's/([^)]*)//g' \
              -e 's/  */ /g' -e 's/^ //' -e 's/ $//') || text=""
      rm -f "$run/speech.wav"
      if [ -z "$text" ]; then
        say dialog-warning
        exit 0
      fi
      printf '%s' "$text" | xclip -selection clipboard
      xdotool type --clearmodifiers --delay 6 -- "$text"
      say complete
      # Read back what was typed, so you can check it. To switch this off,
      # create the file ~/.config/sona/dictate-quiet.
      if [ ! -e "$HOME/.config/sona/dictate-quiet" ]; then
        sleep 0.3
        spd-say -P important -C -w -- "Typed: $text" >/dev/null 2>&1 || true
      fi
    else
      # First press: start listening.
      rm -f "$run/speech.wav"
      pw-record --rate 16000 --channels 1 --format s16 "$run/speech.wav" &
      echo $! > "$run/pid"
      say service-login
    fi
  '';
}
