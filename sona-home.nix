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
  # for support: server 95alive.net, a key Sona Manager makes new each time you ask for help, as the one being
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

  # Linda's add-on that speaks AI coding helpers (Claude Code, Codex) with
  # Linda's own voice (linda/addons/agentSpeech; sona-agent-speech hands it
  # the text). Linda only looks for add-ons in the user's own folder, and
  # wants to be able to write there, so it is copied in, fresh each time
  # so it follows Sona's updates. Linda picks it up the next time it starts.
  home.activation.lindaAgentSpeech = ''
    mkdir -p "$HOME/.config/linda/addons"
    rm -rf "$HOME/.config/linda/addons/agentSpeech"
    cp -r --no-preserve=mode,ownership ${./linda/addons/agentSpeech} "$HOME/.config/linda/addons/agentSpeech"
  '';
}
