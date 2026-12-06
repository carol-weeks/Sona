# reader.nix: sona-reader, which starts the screen reader.
#
# Sona's screen reader is Linda. (Orca used to be offered as a choice; it
# was taken out in December 2026, because Sona's own parts are made for
# Linda and Orca no longer works well with them. Someone who chose Orca
# gets Linda from then on.)
#
#     sona-reader start      at login: start Linda
#     sona-reader restart    Control+Alt+N: start it again
#     sona-reader            say whether it is running
#
# The rule that matters most: nobody is left with a silent computer.

{
  writeShellApplication,
  coreutils,
}:

writeShellApplication {
  name = "sona-reader";
  # Linda itself comes from the system (sona.nix installs it), so that this
  # always starts the same Linda as everything else.
  runtimeInputs = [ coreutils ];
  text = ''
    case "''${1:-}" in
      start|restart)
        exec linda
        ;;
      use)
        if [ "''${2:-}" = linda ]; then
          echo "Linda is your screen reader."
          exit 0
        fi
        echo "Sona's screen reader is Linda. Other screen readers are not part of Sona."
        exit 2
        ;;
      "")
        if linda -k >/dev/null 2>&1; then
          echo "Your screen reader is Linda. It is running."
        else
          echo "Your screen reader is Linda. It is not running."
        fi
        ;;
      name)
        echo linda
        ;;
      *)
        echo "sona-reader start, restart, or nothing to say whether Linda is running."
        exit 2
        ;;
    esac
  '';
}
