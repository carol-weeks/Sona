# sona-home.nix: home settings for a Sona user (the live ISO's user, and
# later anyone who installs Sona). Chase's own account doesn't use this.

{ pkgs, ... }:

{
  # The Sona README on the desktop.
  home.file."Desktop/Sona README.txt".source = ./README.txt;
  # What's new in Sona, newest first. Each update that brings something new
  # adds to WHATS-NEW.txt, so this file on the desktop grows with it.
  home.file."Desktop/What's new in Sona.txt".source = ./WHATS-NEW.txt;

  # Linda's starting settings: the openevv voice, and Linda Remote set up
  # for support: server paralleledition.xyz, a key Sona Manager makes new each time you ask for help, as the one being
  # helped (follower). It only connects when the user asks for help (Sona
  # Manager, Get Help, which switches on "connect when Linda starts" and
  # restarts Linda). The server's certificate is trusted in advance, so
  # there's no question about it.
  #
  # Linda writes to this file itself, so it is copied in once, the first
  # time, and after that left alone.
  home.activation.lindaSettings = ''
    if [ ! -e "$HOME/.config/linda/nvda.ini" ]; then
      mkdir -p "$HOME/.config/linda"
      install -m 600 ${./linda/nvda.ini} "$HOME/.config/linda/nvda.ini"
    fi
  '';

  # Claude Code's own settings file (~/.claude/settings.json) gets:
  # - "axScreenReader": true, Claude Code's Screen Reader Mode: flat text,
  #   no borders or animations. Claude Code only takes this from your own
  #   settings file, not from the settings Sona sets for everyone
  #   (sona-tools.nix).
  # - "terminalProgressBarEnabled": false, no progress bar in the terminal.
  # - CLAUDE_CODE_DISABLE_TERMINAL_TITLE, so Claude Code doesn't put the
  #   spinning circles and the session name in the terminal's title while
  #   it thinks, where Linda would read them.
  # Each is only added when your file doesn't have it yet, so a setting you
  # changed yourself (for example "axScreenReader": false) stays. Nothing
  # else in the file is touched. Only when Claude Code is installed.
  home.activation.claudeScreenReader = ''
    if [ -x /run/current-system/sw/bin/claude ] || [ -x "$HOME/.nix-profile/bin/claude" ] \
        || [ -x "/etc/profiles/per-user/$USER/bin/claude" ]; then
      # "|| true": whatever goes wrong here must not stop the rest of the
      # person's settings from being put in place.
      ${pkgs.python3}/bin/python3 -I - "$HOME/.claude/settings.json" <<'EOF' || true
    import json, os, sys, tempfile
    path = sys.argv[1]
    try:
        with open(path) as f:
            settings = json.load(f)
    except FileNotFoundError:
        settings = {}
    except (OSError, ValueError) as e:
        print(f"Sona: left {path} alone, it couldn't be read ({e}).")
        sys.exit(0)
    if not isinstance(settings, dict):
        sys.exit(0)
    changed = False
    for key, value in (("axScreenReader", True), ("terminalProgressBarEnabled", False)):
        if key not in settings:
            settings[key] = value
            changed = True
    env = settings.get("env")
    if env is None:
        env = settings["env"] = {}
    if isinstance(env, dict) and "CLAUDE_CODE_DISABLE_TERMINAL_TITLE" not in env:
        env["CLAUDE_CODE_DISABLE_TERMINAL_TITLE"] = "1"
        changed = True
    if changed:
        folder = os.path.dirname(path)
        os.makedirs(folder, exist_ok=True)
        fd, tmp = tempfile.mkstemp(dir=folder, prefix=".settings.json.")
        with os.fdopen(fd, "w") as f:
            json.dump(settings, f, indent=2)
            f.write("\n")
        os.replace(tmp, path)
    EOF
    fi
  '';

  # Linda's add-ons that come with Sona:
  # - agentSpeech speaks AI coding helpers (Claude Code, Codex) with Linda's
  #   own voice (sona-agent-speech hands it the text).
  # - zoomEnhancements speaks what happens in a Zoom meeting: who joins and
  #   leaves, host changes, being muted, chat and so on.
  # Linda only looks for add-ons in the user's own folder, and wants to be
  # able to write there, so each is copied in, fresh each time so it follows
  # Sona's updates. Linda picks them up the next time it starts.
  home.activation.lindaAddons = ''
    mkdir -p "$HOME/.config/linda/addons"
    rm -rf "$HOME/.config/linda/addons/agentSpeech"
    cp -r --no-preserve=mode,ownership ${./linda/addons/agentSpeech} "$HOME/.config/linda/addons/agentSpeech"
    rm -rf "$HOME/.config/linda/addons/zoomEnhancements"
    cp -r --no-preserve=mode,ownership ${./linda/addons/zoomEnhancements} "$HOME/.config/linda/addons/zoomEnhancements"
  '';
}
