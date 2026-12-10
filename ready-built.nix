# ready-built.nix: Sona's own parts, fetched ready-built.
#
# Most of what a Sona computer is made of comes ready-built from NixOS's
# own store of packages (cache.nixos.org). Sona's own parts did not: Linda,
# the OpenEVV voice, RHVoice with English only, Fenrir, Sona Manager and
# the rest were built on every computer, at install and again at every
# update that touched them. On a fast computer that is some minutes. On an
# old laptop it can be an hour, with the fan howling.
#
# So Sona keeps a store of its own. GitHub builds those parts after each
# change to Sona, signs them, and puts them on a server
# (.github/workflows/ready-built.yml, ready-built.py). A Sona computer
# looks there too, and downloads a part instead of building it.
#
# - The server is Sona's own, sonalinux.com (until December 2026 it was
#   paralleledition.xyz, Kevin's server). It is asked over https, but the
#   safety does not rest on that: every part is signed with Sona's key,
#   below, and a computer takes nothing whose signature does not fit. So
#   the server only has to hold files; it cannot change what a Sona
#   computer installs, and neither can anyone on the way.
# - If the server does not answer, the parts are built on the computer,
#   as they always were. A server that is down costs about half a minute
#   at an update (measured: five tries of five seconds each).
# - Only free software is in it. NVIDIA's driver, VMware, Spotify, Steam
#   and the like may not be passed on by us; each computer goes on
#   fetching those from their makers.
# - The server sees the internet address of a computer that asks it, as
#   NixOS's own store does. Nothing else is sent.
#
# To switch it off on one computer: Sona Manager, Settings, search for
# "ready-built", or in configuration.nix:
#     sona.readyBuiltParts = false;

{ config, lib, ... }:

let
  # Where the store is, and the public half of the key its parts are
  # signed with. The secret half is kept in GitHub's secrets, and nowhere
  # in this repository.
  store = "https://sonalinux.com/sona-cache";
  key = "sona-cache-1:WsRLh2UQXZ6KZ7vphtecs3kJhcG93ymTOcyFo9JTdq0=";
in
{
  options.sona.readyBuiltParts = lib.mkOption {
    type = lib.types.bool;
    default = true;
    description = ''
      Download Sona's own parts (Linda, the voices, Sona Manager and so
      on) ready-built from Sona's server, instead of building them on
      this computer at every update. Each part is signed, and one that
      was changed on the way is refused. Off: they are built here, which
      takes longer and changes nothing else.
    '';
  };

  # What goes into the store: each file of Sona's adds its own parts here.
  # Only free software belongs in this list.
  options.sona.readyBuilt = lib.mkOption {
    type = lib.types.listOf lib.types.package;
    default = [ ];
    internal = true;
    description = "Sona's own parts that GitHub builds for the store of ready-built parts.";
  };

  config = lib.mkIf config.sona.readyBuiltParts {
    nix.settings = {
      extra-substituters = [ store ];
      extra-trusted-public-keys = [ key ];
      # How long a store is given to answer each time it is tried. Nix
      # tries five times, so a server that is down holds an update up for
      # about half a minute. Left alone it was 76 seconds when measured.
      connect-timeout = 5;
    };
  };
}
