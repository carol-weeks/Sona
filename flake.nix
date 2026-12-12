# flake.nix: Sona, an accessible desktop built on NixOS.
#
# Sona is a desktop of its own with the Linda screen reader talking from the
# start, Sona Manager to look after the computer without the command line,
# and the programs blind people use every day.
#
# Every Sona computer gets Sona from here (github:chasecichorz/Sona),
# so when Sona changes, "Update everything" in Sona Manager brings the
# changes to every computer. This flake also says which versions of NixOS,
# Linda and Home Manager Sona uses (flake.lock), so every computer gets the
# combination that was tested.
#
# Build the live ISO with:
#     nix build .#sona-iso

{
  description = "Sona: an accessible desktop built on NixOS, with the Linda screen reader";

  inputs = {
    # NixOS 26.11. Updates stay inside 26.11: bug and security fixes only.
    nixpkgs.url = "github:NixOS/nixpkgs/nixos-26.11";

    # Linda, the screen reader, from its author's GitHub.
    linda.url = "github:getlinda/linda";

    # Postroom, the email program, from its own GitHub (postroom.nix).
    postroom.url = "github:chasecichorz/postroom";
    postroom.flake = false;

    # Station, the optional radio broadcasting program, from its own
    # GitHub (station.nix).
    station.url = "github:chasecichorz/station";
    station.flake = false;

    # Sona Bluetooth Pairing, by Carol Weeks, from her own GitHub
    # (bt-pair.nix): the pairing helper that says the code aloud and asks
    # in a window the screen reader reads, and "Your phone on this
    # computer". It is under the AGPL-3.0, so it stays in its own
    # repository and Sona only builds it.
    sona-bt-pair.url = "github:carol-weeks/sona-bt-pair";
    sona-bt-pair.flake = false;

    # SonoBus, for playing music and talking together over the internet,
    # from Sona's copy with a control socket (sonobus.nix). Optional.
    sonobus.url = "github:chasecichorz/sonobus";
    sonobus.flake = false;

    # GitHub Notifier: tells people who use GitHub what happens in their
    # repositories, from its own GitHub. Its package.nix says how it is built.
    github-notifier.url = "github:chasecichorz/github-notifier";
    github-notifier.flake = false;

    # Audio games by Josh (jhdrummer3 / sona-groop), from their own GitHub:
    # Open World (an accessible open-world driving and life game), and
    # Road Ready (a driving test practice and life game that opens in Firefox).
    open-world.url = "github:sona-groop/open-world";
    open-world.flake = false;
    road-ready.url = "github:jhdrummer3/road-ready";
    road-ready.flake = false;
    # Space Battles, Chase's audio space combat game (sona/package.nix in it).
    space-battles.url = "github:chasecichorz/space-battles";
    space-battles.flake = false;

    # The Sona Linux Installer: a Windows program that installs Sona with
    # no USB stick. Its Sona side is a NixOS module that the live disc
    # imports (iso.nix), so the disc can be started from Windows and install
    # Sona by itself. Only the live disc uses it.
    sona-linux-installer.url = "github:chasecichorz/sona-linux-installer";
    sona-linux-installer.inputs.nixpkgs.follows = "nixpkgs";

    # Home Manager looks after the settings in each person's home folder.
    # The release that goes with the NixOS release above. Home Manager's
    # main branch moves on to the next release and then warns that its
    # version and NixOS's don't match.
    home-manager.url = "github:nix-community/home-manager/release-26.11";
    home-manager.inputs.nixpkgs.follows = "nixpkgs";
  };

  outputs = { self, nixpkgs, linda, postroom, sona-bt-pair, station, sonobus, github-notifier, open-world, road-ready, space-battles, sona-linux-installer, home-manager, ... }:
    let
      lib = nixpkgs.lib;

      # Every input's source (and their inputs' sources). The live ISO
      # carries them so installing needs no download, and installed
      # computers keep them so cleaning up never deletes what a rebuild
      # needs.
      sources = input: [ input.outPath ]
        ++ lib.concatMap sources (builtins.attrValues (input.inputs or { }));
      sonaSources = lib.unique ([ self.outPath ]
        ++ lib.concatMap sources [ nixpkgs linda postroom sona-bt-pair station sonobus github-notifier open-world road-ready space-battles sona-linux-installer home-manager ]);

      readJSON = dir: name: default:
        if builtins.pathExists (dir + "/${name}")
        then builtins.fromJSON (builtins.readFile (dir + "/${name}"))
        else default;

      # One Sona computer.
      #   name:        its name after "#" in /etc/nixos#name
      #   dir:         its /etc/nixos folder (./. in its flake.nix), where
      #                Sona Manager keeps its sona-*.json files
      #   users:       the people who get Sona's desktop settings (people
      #                added in Sona Manager's Accounts tab get them too)
      #   modules:     its own files, such as configuration.nix
      #   homeModules: extra home settings for someone: { name = [ ./x.nix ]; }
      sonaSystem = args: lib.nixosSystem {
        system = "x86_64-linux";
        specialArgs = sonaArgs;
        modules = sonaModules args;
      };
      # What Sona's files are handed besides the usual: where Linda and
      # Sona's own programs come from.
      sonaArgs = { inherit linda postroom sona-bt-pair station sonobus github-notifier open-world road-ready space-battles; };
      # The files a Sona computer is made of. (The test in a virtual machine
      # further down is made of the same ones.)
      sonaModules = { name ? "sona", dir, users ? [ ], modules ? [ ], homeModules ? { } }:
        let
          added = lib.attrNames (lib.filterAttrs (n: p: p.new or false)
            (readJSON dir "sona-users.json" { }));
        in
        [
          ./sona.nix
          (import ./sona-extra.nix { inherit dir; })
          {
            # Where Sona Manager rebuilds this computer from, and what it
            # changed.
            sona.flake = "/etc/nixos#${name}";
            sona.apps = readJSON dir "sona-apps.json" [ ];
            sona.services = readJSON dir "sona-services.json" { };
            # Programs that come with Sona and were removed by this
            # computer's person (sona-programs.nix). No file: everything.
            sona.programChoice = readJSON dir "sona-programs.json" { };
            system.extraDependencies = sonaSources;
          }
          home-manager.nixosModules.home-manager
          {
            home-manager.useGlobalPkgs = true;
            home-manager.useUserPackages = true;
            # When a file of the person's own is in the way of one of
            # Sona's (a copy of the README put back from a backup, say,
            # where Sona keeps a link to the newest one), it is moved
            # aside as NAME.kept-by-sona and Sona's goes in. Left to
            # itself Home Manager stops there instead, and then none of
            # the person's Sona settings were put in place: not at that
            # start, and not at any start or update after it.
            home-manager.backupFileExtension = "kept-by-sona";
            home-manager.overwriteBackup = true;
            home-manager.users = lib.genAttrs (lib.unique (users ++ added)) (user: {
              imports = [ ./home.nix ./sona-home.nix ] ++ (homeModules.${user} or [ ]);
            });
          }
        ] ++ modules;

      # The person the checks below use, set up the way the installer sets
      # up the person who installs Sona. Without anyone, the half of Sona
      # that lives in each person's home folder (home.nix and sona-home.nix:
      # the sound packs, the desktop settings, Linda's add-ons) was never
      # built by the daily check, so a fault in it would have passed and
      # then stopped the update on every real computer.
      testPerson = {
        users.users.sona = {
          isNormalUser = true;
          description = "Sona";
          extraGroups = [ "networkmanager" "wheel" "audio" "video" "brlapi" ];
        };
        services.displayManager.autoLogin = {
          enable = true;
          user = "sona";
        };
        system.stateVersion = "26.11";
      };

      # A computer set up for Sona Kids (kids.nix): a child's account "kid"
      # that logs in automatically to the locked kids launcher, and a
      # grown-up admin "parent" whose password leaves it. The kids VM test
      # (checks/kids-test.py) boots this. The tiles are a small, light set,
      # so the test does not wait on a heavy program.
      kidsTestPerson = {
        users.users.kid = {
          isNormalUser = true;
          description = "Conner";
          extraGroups = [ "audio" "video" ];
        };
        users.users.parent = {
          isNormalUser = true;
          description = "Parent";
          extraGroups = [ "wheel" "networkmanager" "audio" "video" ];
          password = "parentpw";
        };
        services.displayManager.autoLogin = {
          enable = true;
          user = "kid";
        };
        sona.kids.users = [ "kid" ];
        sona.kids.parent = "parent";
        sona.kids.tiles = [
          # Calculator first (a light, known window) so the test can open
          # and close it quickly; Memory Match shows a real child's game
          # is listed too.
          { label = "Calculator"; command = "gnome-calculator"; icon = "accessories-calculator";
            color = "#1565c0"; }
          { label = "Memory Match"; command = "purple-desserts"; icon = "applications-games";
            color = "#6a1b9a"; }
        ];
        system.stateVersion = "26.11";
      };
    in
    {
      lib = { inherit sonaSystem; };

      # The live ISO (iso.nix), with the installer (installer.nix).
      nixosConfigurations.sona-iso = lib.nixosSystem {
        system = "x86_64-linux";
        specialArgs = {
          inherit linda postroom sona-bt-pair station sonobus github-notifier open-world road-ready space-battles sona-linux-installer;
          sonaInputs = sonaSources;
          sonaSelf = self;
        };
        modules = [
          ./iso.nix
          ./installer.nix
          home-manager.nixosModules.home-manager
          {
            home-manager.useGlobalPkgs = true;
            home-manager.useUserPackages = true;
            # As on an installed computer (sonaModules above).
            home-manager.backupFileExtension = "kept-by-sona";
            home-manager.overwriteBackup = true;
            # The live user gets Sona's desktop settings too.
            home-manager.users.nixos = {
              imports = [ ./home.nix ./sona-home.nix ];
            };
          }
        ];
      };
      # The dedicated "Sona Kids" live image (kids-iso.nix): an ordinary
      # Sona that boots straight into the locked kids launcher.
      #     nix build .#sona-kids-iso
      nixosConfigurations.sona-kids-iso = lib.nixosSystem {
        system = "x86_64-linux";
        specialArgs = {
          inherit linda postroom sona-bt-pair station sonobus github-notifier open-world road-ready space-battles;
          sonaInputs = sonaSources;
          sonaSelf = self;
        };
        modules = [
          ./kids-iso.nix
          ./installer.nix
          home-manager.nixosModules.home-manager
          {
            home-manager.useGlobalPkgs = true;
            home-manager.useUserPackages = true;
            home-manager.backupFileExtension = "kept-by-sona";
            home-manager.overwriteBackup = true;
            home-manager.users.nixos = {
              imports = [ ./home.nix ./sona-home.nix ];
            };
          }
        ];
      };

      # The live ISO, and Sona's own programs (the ones NixOS doesn't have),
      # so they can be built on their own: nix build .#sona-iso, .#teamtalk...
      packages.x86_64-linux =
        let
          # The package set of an ordinary installed Sona computer (not the
          # ISO's, which changes the installer), so what GitHub builds is
          # exactly what Sona computers ask the download server for.
          # It has one person in it (testPerson, above).
          system = sonaSystem {
            dir = ./.;
            users = [ "sona" ];
            modules = [
              testPerson
              {
                fileSystems."/" = { device = "/dev/disk/by-label/root"; fsType = "ext4"; };
                boot.loader.grub.enable = false;
              }
            ];
          };
          pkgs = system.pkgs;
        in
        {
          sona-iso = self.nixosConfigurations.sona-iso.config.system.build.isoImage;
          # What the Sona Linux Installer for Windows takes from the live
          # disc besides its store: the kernel, the initrd that finds the
          # store on the SONAWIN partition, the boot loader and boot.json
          # (sona-from-windows.nix in the installer's repository).
          sona-from-windows-files = self.nixosConfigurations.sona-iso.config.system.build.sonaFromWindows;
          sona-kids-iso = self.nixosConfigurations.sona-kids-iso.config.system.build.isoImage;
          # A whole installed Sona system. The daily version refresh on
          # GitHub builds this before it lets new versions of Linda or
          # NixOS into main (.github/workflows/refresh-versions.yml).
          sona-system = system.config.system.build.toplevel;
          # Sona Manager and the Sona desktop's own programs, by themselves.
          sona-manager = nixpkgs.lib.findFirst (p: (p.pname or "") == "sona-manager") null
            system.config.environment.systemPackages;
          # Sona, started in a virtual machine nobody sees, as a person
          # logging in for the first time: it must reach the desktop by
          # itself, the screen reader must be running, and speech must
          # really come out, from the screen reader and from every Speech
          # Dispatcher voice. The sound is recorded and measured
          # (checks/vm-test.py). The daily version refresh runs it after
          # the build, because a system that builds can still be silent.
          #     nix build -L .#sona-vm-test
          sona-vm-test = nixpkgs.lib.nixos.runTest {
            name = "sona-starts-and-talks";
            hostPkgs = nixpkgs.legacyPackages.x86_64-linux;
            node.specialArgs = sonaArgs;
            nodes.machine = { pkgs, ... }: {
              imports = sonaModules {
                dir = ./.;
                users = [ "sona" ];
                modules = [ testPerson ];
              };
              virtualisation.memorySize = 4096;
              virtualisation.cores = 4;
              virtualisation.diskSize = 8192;
              # A sound card that leads nowhere, so sound is set up as on a
              # real computer and what is played can be recorded.
              virtualisation.qemu.options = [
                "-audiodev none,id=nowhere"
                "-device intel-hda"
                "-device hda-output,audiodev=nowhere"
                # Somewhere to plug a USB stick in, while the test runs.
                "-device qemu-xhci,id=usb"
              ];
              environment.systemPackages = [
                # Run a command as the logged-in person, inside their
                # desktop: sona-test-as 'COMMAND'
                # The command goes through a file, so that quotes in it
                # stay as they are, and "su -" gives it the person's own
                # surroundings and nothing of the administrator's.
                (pkgs.writeShellScriptBin "sona-test-as" ''
                  uid=$(id -u sona)
                  file=$(${pkgs.coreutils}/bin/mktemp /tmp/sona-test-as.XXXXXX)
                  {
                    echo "export DISPLAY=:0 XDG_RUNTIME_DIR=/run/user/$uid"
                    echo "export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$uid/bus"
                    echo "rm -f $file"
                    printf '%s\n' "$1"
                  } > "$file"
                  ${pkgs.coreutils}/bin/chown sona "$file"
                  exec su - sona -c ". $file"
                '')
                # How loud a recording is, as one number: 0 is silence.
                (pkgs.writeShellScriptBin "sona-test-loudness" ''
                  ${pkgs.sox}/bin/sox "$1" -n stat 2>&1 | ${pkgs.gawk}/bin/awk '/RMS +amplitude/ { print $3 }'
                '')
              ];
            };
            testScript = builtins.readFile ./checks/vm-test.py;
          };
          # Sona's talking login screen (login-screen.nix), in a virtual
          # machine nobody sees, on a computer where automatic login was
          # turned off the old way (sona.consoleLogin): it must say "Sona
          # login" and ask for the password, say that a wrong password is
          # wrong, and then log in to a desktop where the screen reader
          # talks. What comes out of the machine's sound card is recorded
          # into this build's result (checks/login-test.py).
          #     nix build -L .#sona-login-test
          sona-login-test = nixpkgs.lib.nixos.runTest {
            name = "sona-login-screen-talks";
            hostPkgs = nixpkgs.legacyPackages.x86_64-linux;
            node.specialArgs = sonaArgs;
            nodes.machine = { pkgs, ... }: {
              imports = sonaModules {
                dir = ./.;
                users = [ "sona" ];
                modules = [
                  testPerson
                  {
                    # Automatic login off, as Sona Manager turned it off
                    # before December 2026: the person is still named.
                    services.displayManager.autoLogin.enable = lib.mkForce false;
                    sona.consoleLogin = true;
                    users.users.sona.password = "sona";
                  }
                ];
              };
              virtualisation.memorySize = 4096;
              virtualisation.cores = 4;
              virtualisation.diskSize = 8192;
              virtualisation.qemu.options = [
                "-audiodev none,id=nowhere"
                "-device intel-hda"
                "-device hda-output,audiodev=nowhere"
              ];
              environment.systemPackages = [
                (pkgs.writeShellScriptBin "sona-test-as" ''
                  uid=$(id -u sona)
                  file=$(${pkgs.coreutils}/bin/mktemp /tmp/sona-test-as.XXXXXX)
                  {
                    echo "export DISPLAY=:0 XDG_RUNTIME_DIR=/run/user/$uid"
                    echo "export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$uid/bus"
                    echo "rm -f $file"
                    printf '%s\n' "$1"
                  } > "$file"
                  ${pkgs.coreutils}/bin/chown sona "$file"
                  exec su - sona -c ". $file"
                '')
              ];
            };
            testScript = builtins.readFile ./checks/login-test.py;
          };
          # Braille displays (braille.nix, and "sona braille" in Sona
          # Manager), in a small virtual machine nobody sees: BRLTTY must
          # start for a USB braille plug and for the display chosen in Sona
          # Manager, at once and after a restart, and a program signing in
          # the way Linda does must get in and show braille on a stand-in
          # display (checks/braille-test.py). No real display, no Bluetooth.
          #     nix build -L .#sona-braille-test
          sona-braille-test = nixpkgs.lib.nixos.runTest {
            name = "sona-braille-displays";
            hostPkgs = nixpkgs.legacyPackages.x86_64-linux;
            nodes.machine = { pkgs, ... }: {
              imports = [ ./braille.nix ];
              services.brltty.enable = true;
              # Otherwise the idle USB controller sleeps and misses the plug.
              boot.kernelParams = [ "usbcore.autosuspend=-1" ];
              users.users.alice = { isNormalUser = true; extraGroups = [ "brlapi" ]; };
              users.users.bob.isNormalUser = true;
              virtualisation.qemu.options = [
                # Where the USB serial plug goes in, and what is behind it.
                "-device qemu-xhci,id=usb"
                "-chardev ringbuf,id=brl"
              ];
              environment.systemPackages = [ pkgs.python3 ];
              # BrlAPI's own library, from BRLTTY itself.
              environment.variables.SONA_TEST_LIBBRLAPI = "${pkgs.brltty}/lib/libbrlapi.so";
              environment.etc."sona-test/sona".source = ./sona-tools/sona;
              environment.etc."sona-test/braille-standin.py".source = ./checks/braille-standin.py;
              environment.etc."sona-test/braille-client.py".source = ./checks/braille-client.py;
            };
            testScript = builtins.readFile ./checks/braille-test.py;
          };
          # Sona with a finger: the same virtual machine, with a made-up
          # touchscreen (checks/touch.py), tapping, holding and swiping in
          # the windows people use most (checks/touch-test.py). Not run by
          # GitHub; by hand, after a change to how windows take the mouse:
          #     nix build -L .#sona-touch-test
          sona-touch-test = nixpkgs.lib.nixos.runTest {
            name = "sona-with-a-finger";
            hostPkgs = nixpkgs.legacyPackages.x86_64-linux;
            node.specialArgs = sonaArgs;
            nodes.machine = { pkgs, ... }: {
              imports = sonaModules {
                dir = ./.;
                users = [ "sona" ];
                modules = [ testPerson ];
              };
              virtualisation.memorySize = 4096;
              virtualisation.cores = 4;
              virtualisation.diskSize = 8192;
              virtualisation.qemu.options = [
                "-audiodev none,id=nowhere"
                "-device intel-hda"
                "-device hda-output,audiodev=nowhere"
              ];
              boot.kernelModules = [ "uinput" ];
              environment.systemPackages = [
                (pkgs.writeShellScriptBin "sona-test-as" ''
                  uid=$(id -u sona)
                  file=$(${pkgs.coreutils}/bin/mktemp /tmp/sona-test-as.XXXXXX)
                  {
                    echo "export DISPLAY=:0 XDG_RUNTIME_DIR=/run/user/$uid"
                    echo "export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$uid/bus"
                    echo "rm -f $file"
                    printf '%s\n' "$1"
                  } > "$file"
                  ${pkgs.coreutils}/bin/chown sona "$file"
                  exec su - sona -c ". $file"
                '')
                # The made-up touchscreen, and where things are on the
                # screen (checks/touch.py).
                (pkgs.writeShellScriptBin "sona-test-touch" ''
                  export GI_TYPELIB_PATH=${pkgs.at-spi2-core}/lib/girepository-1.0:${pkgs.glib.out}/lib/girepository-1.0:${pkgs.gobject-introspection}/lib/girepository-1.0
                  exec ${pkgs.python3.withPackages (ps: [ ps.evdev ps.pyatspi ps.pygobject3 ])}/bin/python3 ${./checks/touch.py} "$@"
                '')
                pkgs.xdotool
                pkgs.xinput
                pkgs.xdpyinfo
                pkgs.xwininfo
                pkgs.xprop
              ];
            };
            testScript = builtins.readFile ./checks/touch-test.py;
          };
          # Every key of the Sona desktop, in the same virtual machine, with
          # the screen reader running and writing down what it says: each
          # key must do what it is for, and what happens must be spoken.
          # Also keys pressed twice, keys while a window or menu is open,
          # other keyboard layouts, Num Lock and Caps Lock, and Linda's own
          # keys (checks/desktop-keys-test.py). Not run by GitHub; by hand,
          # after a change to the desktop's keys:
          #     nix build -L .#sona-desktop-keys-test
          sona-desktop-keys-test = nixpkgs.lib.nixos.runTest {
            name = "sona-desktop-keys";
            hostPkgs = nixpkgs.legacyPackages.x86_64-linux;
            node.specialArgs = sonaArgs;
            nodes.machine = { pkgs, ... }: {
              imports = sonaModules {
                dir = ./.;
                users = [ "sona" ];
                modules = [ testPerson ];
              };
              virtualisation.memorySize = 4096;
              virtualisation.cores = 4;
              virtualisation.diskSize = 8192;
              virtualisation.qemu.options = [
                "-audiodev none,id=nowhere"
                "-device intel-hda"
                "-device hda-output,audiodev=nowhere"
              ];
              environment.systemPackages = [
                (pkgs.writeShellScriptBin "sona-test-as" ''
                  uid=$(id -u sona)
                  file=$(${pkgs.coreutils}/bin/mktemp /tmp/sona-test-as.XXXXXX)
                  {
                    echo "export DISPLAY=:0 XDG_RUNTIME_DIR=/run/user/$uid"
                    echo "export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$uid/bus"
                    echo "rm -f $file"
                    printf '%s\n' "$1"
                  } > "$file"
                  ${pkgs.coreutils}/bin/chown sona "$file"
                  exec su - sona -c ". $file"
                '')
                (pkgs.writeShellScriptBin "sona-test-loudness" ''
                  ${pkgs.sox}/bin/sox "$1" -n stat 2>&1 | ${pkgs.gawk}/bin/awk '/RMS +amplitude/ { print $3 }'
                '')
                # (xprop, xset and setxkbmap come with every Sona.)
                pkgs.xdotool
              ];
            };
            testScript = builtins.readFile ./checks/desktop-keys-test.py;
          };
          # The keys of Sona Studio, typed on the virtual machine's own
          # keyboard while the screen reader runs, so that every key goes
          # the way a person's does: through Linda first. Each key must
          # arrive (Sona Studio writes down the keys it gets) and do what it
          # is for (what it says, and what Linda then speaks). Tests that
          # read a window with no screen reader running cannot see a key
          # the screen reader keeps for itself: that is how L, M, S and the
          # other letters in Sona Studio's lists were lost once. The same
          # keys are then tried on Sona Studio as it was before that was put
          # right, where the letters must be lost: if they arrive there,
          # this test proves nothing any more. Then the letter keys of
          # Virtual Cables and Sona Manager, the same two ways, and how long
          # a key takes with and without Linda (checks/studio-keys-test.py).
          # Not run by GitHub; by hand, before a release and after a change
          # to keys or lists, or a new Linda:
          #     nix build -L .#sona-studio-keys-test
          sona-studio-keys-test =
            let
              # A program as it was before its lists were given the plain
              # role "list": made for this test only, never installed.
              before = package: file: package.overrideAttrs (old: {
                pname = "${old.pname}-before-letter-keys";
                postPatch = (old.postPatch or "") + ''
                  substituteInPlace ${file} --replace-fail \
                    "get_accessible().set_role(Atk.Role.LIST)" "get_accessible()"
                '';
              });
              studioBefore = before self.packages.x86_64-linux.sona-studio "sonastudio/a11y.py";
              cablesBefore = before self.packages.x86_64-linux.virtual-cables "virtual-cables";
              managerBefore = before self.packages.x86_64-linux.sona-manager "sona";
            in
            nixpkgs.lib.nixos.runTest {
              name = "sona-studio-keys-with-linda";
              hostPkgs = nixpkgs.legacyPackages.x86_64-linux;
              node.specialArgs = sonaArgs;
              nodes.machine = { pkgs, config, ... }: {
                imports = sonaModules {
                  dir = ./.;
                  users = [ "sona" ];
                  modules = [ testPerson ];
                };
                virtualisation.memorySize = 4096;
                virtualisation.cores = 4;
                virtualisation.diskSize = 8192;
                # A sound card that leads nowhere, with a microphone that
                # hears nothing: Virtual Cables lists the microphone, and
                # its cables are made in the machine's own sound system.
                virtualisation.qemu.options = [
                  "-audiodev none,id=nowhere"
                  "-device intel-hda"
                  "-device hda-duplex,audiodev=nowhere"
                ];
                environment.systemPackages = [
                  (pkgs.writeShellScriptBin "sona-test-as" ''
                    uid=$(id -u sona)
                    file=$(${pkgs.coreutils}/bin/mktemp /tmp/sona-test-as.XXXXXX)
                    {
                      echo "export DISPLAY=:0 XDG_RUNTIME_DIR=/run/user/$uid"
                      echo "export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$uid/bus"
                      echo "rm -f $file"
                      printf '%s\n' "$1"
                    } > "$file"
                    ${pkgs.coreutils}/bin/chown sona "$file"
                    exec su - sona -c ". $file"
                  '')
                  (pkgs.writeShellScriptBin "sona-test-loudness" ''
                    ${pkgs.sox}/bin/sox "$1" -n stat 2>&1 | ${pkgs.gawk}/bin/awk '/RMS +amplitude/ { print $3 }'
                  '')
                  # What a screen reader finds in a window: where the
                  # keyboard is, and the words in Messages
                  # (checks/window-look.py).
                  (pkgs.writeShellScriptBin "sona-test-look" ''
                    export GI_TYPELIB_PATH=${pkgs.at-spi2-core}/lib/girepository-1.0:${pkgs.glib.out}/lib/girepository-1.0:${pkgs.gobject-introspection}/lib/girepository-1.0
                    exec ${pkgs.python3.withPackages (ps: [ ps.pyatspi ps.pygobject3 ])}/bin/python3 ${./checks/window-look.py} "$@"
                  '')
                  # The programs as they were before (see above).
                  (pkgs.writeShellScriptBin "sona-test-studio-before" ''exec ${studioBefore}/bin/sona-studio "$@"'')
                  (pkgs.writeShellScriptBin "sona-test-cables-before" ''exec ${cablesBefore}/bin/virtual-cables "$@"'')
                  (pkgs.writeShellScriptBin "sona-test-manager-before" ''exec ${managerBefore}/bin/sona "$@"'')
                  # A stand-in for "nix", for Sona Manager's window only: it
                  # is what T (try a program) runs. Sona Manager looks in
                  # the system's own folder of programs first, so the
                  # stand-in has to be there. It is itself only for a
                  # program started with SONA_TEST_NIX_LOG set (the test's
                  # Sona Manager): there it answers a search with two
                  # made-up programs, says they exist, and refuses to fetch
                  # or start anything, writing down each thing it was
                  # asked. For everything else in the machine it is the
                  # real nix.
                  (lib.hiPrio (pkgs.writeShellScriptBin "nix" ''
                    real=${config.nix.package}/bin/nix
                    if [ -z "$SONA_TEST_NIX_LOG" ]; then
                      exec "$real" "$@"
                    fi
                    case "$1" in
                      search)
                        echo "nix $*" >> "$SONA_TEST_NIX_LOG"
                        echo '{"legacyPackages.x86_64-linux.keystest-first": {"pname": "keystest-first", "version": "1.0", "description": "A made-up program for the keys test"}, "legacyPackages.x86_64-linux.keystest-second": {"pname": "keystest-second", "version": "2.0", "description": "Another made-up program, tried with T"}}'
                        ;;
                      eval)
                        echo "nix $*" >> "$SONA_TEST_NIX_LOG"
                        case "$*" in
                          *keystest-*.name) printf '%s' keystest ;;
                          *keystest-*.meta.mainProgram) printf '%s' keystest ;;
                          *) exit 1 ;;
                        esac
                        ;;
                      build | shell | run | profile)
                        echo "nix $*" >> "$SONA_TEST_NIX_LOG"
                        echo "error: unable to download: this is the keys test's stand-in for nix" >&2
                        exit 1
                        ;;
                      *)
                        exec "$real" "$@"
                        ;;
                    esac
                  ''))
                  # (For the names of windows only: every key in this test
                  # is typed on the machine's own keyboard.)
                  pkgs.xdotool
                ];
              };
              testScript = builtins.readFile ./checks/studio-keys-test.py;
            };
          # Sona Kids, in a virtual machine nobody sees (checks/kids-test.py):
          # it must boot straight into the locked kids launcher, show the
          # tiles, have no way to a terminal, browser or the normal menu,
          # open one app and come back to the grid, and start the screen
          # reader (and really speak) when a parent turns it on.
          #     nix build -L .#sona-kids-vm-test
          sona-kids-vm-test = nixpkgs.lib.nixos.runTest {
            name = "sona-kids-starts-locked";
            hostPkgs = nixpkgs.legacyPackages.x86_64-linux;
            node.specialArgs = sonaArgs;
            nodes.machine = { pkgs, ... }: {
              imports = sonaModules {
                dir = ./.;
                users = [ "kid" "parent" ];
                modules = [ kidsTestPerson ];
              };
              virtualisation.memorySize = 4096;
              virtualisation.cores = 4;
              virtualisation.diskSize = 8192;
              virtualisation.qemu.options = [
                "-audiodev none,id=nowhere"
                "-device intel-hda"
                "-device hda-output,audiodev=nowhere"
              ];
              environment.systemPackages = [
                # Run a command as the child, inside their kids session.
                (pkgs.writeShellScriptBin "sona-test-as" ''
                  uid=$(id -u kid)
                  file=$(${pkgs.coreutils}/bin/mktemp /tmp/sona-test-as.XXXXXX)
                  {
                    echo "export DISPLAY=:0 XDG_RUNTIME_DIR=/run/user/$uid"
                    echo "export DBUS_SESSION_BUS_ADDRESS=unix:path=/run/user/$uid/bus"
                    echo "rm -f $file"
                    printf '%s\n' "$1"
                  } > "$file"
                  ${pkgs.coreutils}/bin/chown kid "$file"
                  exec su - kid -c ". $file"
                '')
                (pkgs.writeShellScriptBin "sona-test-loudness" ''
                  ${pkgs.sox}/bin/sox "$1" -n stat 2>&1 | ${pkgs.gawk}/bin/awk '/RMS +amplitude/ { print $3 }'
                '')
              ];
            };
            testScript = builtins.readFile ./checks/kids-test.py;
          };
          teamtalk = pkgs.callPackage ./teamtalk.nix { };
          rsgames = pkgs.callPackage ./rsgames.nix { };
          # CodeRabbit's command line (not free software, like Claude Code).
          coderabbit = (import nixpkgs { system = "x86_64-linux"; config.allowUnfree = true; }).callPackage ./coderabbit/package.nix { };
          barnard = pkgs.callPackage ./barnard.nix { };
          fenrir = pkgs.callPackage ./fenrir.nix { };
          sona-dictate = pkgs.callPackage ./dictate.nix { };
          sona-reader = pkgs.callPackage ./reader.nix { };
          sona-assist = pkgs.callPackage ./assist.nix { };
          virtual-cables = pkgs.callPackage ./virtual-cables.nix { };
          xp-theme = pkgs.callPackage ./xp-theme.nix { };
          postroom = pkgs.callPackage ./postroom.nix { src = postroom; };
          sona-bt-pair = pkgs.callPackage ./bt-pair.nix { src = sona-bt-pair; };
          station = pkgs.sona-station;
          sonobus = pkgs.sona-sonobus;
          # Windows plugins for Sona Studio (optional; sona-studio/windows-plugins.nix).
          sona-studio-windows-plugins = pkgs.sona-studio-windows-plugins;
          # More effects for Sona Studio, as packs (optional; sona-studio/effect-packs.nix).
          sona-studio-effects-lsp = pkgs.sona-studio-effects-lsp;
          sona-studio-effects-calf = pkgs.sona-studio-effects-calf;
          sona-studio-effects-x42 = pkgs.sona-studio-effects-x42;
          sona-studio-effects-airwindows = pkgs.sona-studio-effects-airwindows;
          sona-studio-effects-chow = pkgs.sona-studio-effects-chow;
          sona-studio-effects-zam = pkgs.sona-studio-effects-zam;
          sona-studio-effects-guitar = pkgs.sona-studio-effects-guitar;
          # More instruments for Sona Studio, as packs (optional; sona-studio/instrument-packs.nix).
          sona-studio-instruments-obxd-tal = pkgs.sona-studio-instruments-obxd-tal;
          sona-studio-instruments-string-machine = pkgs.sona-studio-instruments-string-machine;
          sona-studio-instruments-helm = pkgs.sona-studio-instruments-helm;
          sona-studio-instruments-jc303 = pkgs.sona-studio-instruments-jc303;
          sona-studio-instruments-synthv1 = pkgs.sona-studio-instruments-synthv1;
          sona-studio-instruments-gm-fluidr3 = pkgs.sona-studio-instruments-gm-fluidr3;
          sona-studio-instruments-gm-musescore = pkgs.sona-studio-instruments-gm-musescore;
          sona-media-center = pkgs.callPackage ./sona-media-center/package.nix { };
          audiovault-desktop = pkgs.callPackage ./audiovault-desktop/package.nix { };
          github-notifier = pkgs.callPackage "${github-notifier}/package.nix" { };
          open-world =
            if builtins.pathExists "${open-world}/package.nix"
            then pkgs.callPackage "${open-world}/package.nix" { }
            else import "${open-world}/default.nix" { inherit pkgs; };
          road-ready = pkgs.callPackage "${road-ready}/sona/package.nix" { };
          space-battles = pkgs.callPackage "${space-battles}/sona/package.nix" { };
          talking-maps = pkgs.callPackage ./talking-maps/package.nix { };
          # Sona's own parts that GitHub builds, signs and puts in the store
          # of ready-built parts, one link to each. ready-built.nix says
          # what the store is for; sona.nix and sona-tools.nix say which
          # parts (sona.readyBuilt).
          sona-ready-built = pkgs.linkFarm "sona-ready-built"
            (lib.imap0 (i: p: { name = "${toString i}-${lib.getName p}"; path = p; })
              system.config.sona.readyBuilt);
          sona-jukebox = pkgs.callPackage ./sona-jukebox/package.nix { };
          sona-kids = pkgs.callPackage ./sona-kids.nix { };
          # Sona Studio, the music program (sona-studio/README.md).
          sona-studio = pkgs.callPackage ./sona-studio/package.nix { };
          lifepulse-atlas = pkgs.callPackage ./carol/lifepulse-atlas/package.nix { };
          storyshelf = pkgs.callPackage ./carol/storyshelf/package.nix { };
          purple-desserts = pkgs.callPackage ./carol/purple-desserts/package.nix { };
          alt-f4-closer = pkgs.callPackage ./alt-f4-closer/package.nix { };
          # Linda and OpenEVV, so GitHub can check new versions build.
          linda = linda.packages.x86_64-linux.default;
          openevv-speechd = pkgs.callPackage ./openevv-speechd.nix { src = linda.inputs.openevv; };
        };

      # Quick checks of Sona itself. "nix flake check" runs them. Run them
      # on every pull request before it is merged (GitHub no longer does),
      # so a mistake a computer can find is found before it is sent to
      # every Sona computer. They build no system and no install
      # disc, and take a few minutes.
      checks.x86_64-linux =
        let
          pkgs = nixpkgs.legacyPackages.x86_64-linux;
          # Programs that come with Sona and can be removed
          # (sona-programs.nix). A computer whose person removed nothing
          # has every one of them, and one that removed them all (the made-up
          # /etc/nixos in checks/removed-all) has none, except Purple
          # Desserts while a Sona Kids account uses it.
          removableNames = [ "sona-media-center" "sona-teamtalk-bot" "talking-maps"
            "sona-jukebox" "open-world" "road-ready" "sona-clock-sounds" "sona-bt-pair"
            "lifepulse-atlas" "storyshelf" "purple-desserts" "alt-f4-closer" ];
          namesIn = config: map (p: lib.getName p) config.environment.systemPackages;
          made = dir: extra: (sonaSystem {
            inherit dir;
            users = [ "sona" ];
            modules = [ testPerson extra {
              fileSystems."/" = { device = "/dev/disk/by-label/root"; fsType = "ext4"; };
              boot.loader.grub.enable = false;
            } ];
          }).config;
          everything = namesIn (made ./. { });
          noneLeft = namesIn (made ./checks/removed-all { });
          kidsLeft = namesIn (made ./checks/removed-all { sona.kids.users = [ "sona" ]; });
          minimalLeft = namesIn (made ./. {
            sona.programChoice = { base = "minimal"; removed = [ ]; added = [ ]; };
          });
          rawRemovedLeft = namesIn (made ./. {
            sona.programChoice = { base = "full"; removed = [ "linda" "audiovault" ]; added = [ ]; };
          });
          removableChecked =
            assert lib.assertMsg (lib.all (n: builtins.elem n everything) removableNames)
              "A computer that removed nothing is missing one of: ${toString removableNames}";
            assert lib.assertMsg (!lib.any (n: builtins.elem n noneLeft) removableNames)
              "A computer that removed everything still has one of: ${toString removableNames}";
            assert lib.assertMsg (builtins.elem "purple-desserts" kidsLeft
                && !builtins.elem "talking-maps" kidsLeft)
              "Sona Kids does not keep Purple Desserts, or keeps too much";
            assert lib.assertMsg (builtins.elem "brave" minimalLeft
                && builtins.elem "sona-dictate" minimalLeft
                && builtins.elem "linda" minimalLeft)
              "Minimal Sona is missing brave, sona-dictate or linda";
            assert lib.assertMsg (!builtins.elem "thunderbird" minimalLeft
                && !builtins.elem "orca" minimalLeft
                && !builtins.elem "sona-media-center" minimalLeft)
              "Minimal Sona still includes full-only programs";
            assert lib.assertMsg (!builtins.elem "linda" rawRemovedLeft
                && !builtins.elem "audiovault" rawRemovedLeft)
              "Removing raw or core packages left one in systemPackages";
            "removable programs: nothing removed keeps all, all removed leaves none, minimal and raw removal work";
        in
        {
          # Every Python program parses and uses no name that isn't there,
          # the shell scripts pass shellcheck, the JSON files are valid,
          # and no merge markers are left in a file (checks/programs.sh).
          programs = pkgs.runCommand "sona-programs-check"
            { nativeBuildInputs = [ pkgs.python3 pkgs.python3Packages.pyflakes pkgs.shellcheck ]; }
            ''
              bash ${./checks/programs.sh} ${self}
              # Programs that come with Sona and can be removed and put back
              # (sona-programs.nix): Sona Manager's side, against a made-up
              # /etc/nixos, and the Talking Clock without its sound packs
              # (checks/removable-programs-test.py). The systems themselves
              # were checked when this was evaluated (removableChecked).
              echo "${removableChecked}"
              python3 ${./checks/removable-programs-test.py} ${self}
              # How notifications are turned into the words that are
              # spoken and listed (checks/notify-test.py).
              python3 ${./checks/notify-test.py} ${self}
              # Changing the Sona Main Menu: renamed, moved, hidden and new
              # entries, own groups and order, Add to Desktop and Restore,
              # in a scratch folder (checks/menu-edit-test.py).
              python3 ${./checks/menu-edit-test.py} ${self}
              # Google Drive with your own Google key, in Sona Manager's
              # Cloud Storage, against a stand-in rclone
              # (checks/cloud-key-test.py).
              python3 ${./checks/cloud-key-test.py} ${self}
              # After an update, "log out and back in" only when the desktop
              # really changed, not when only its store path moved
              # (checks/logout-advice-test.py).
              python3 ${./checks/logout-advice-test.py} ${self}
              # Turning automatic login off or on, when the old hidden
              # sona.consoleLogin setting has to be taken out
              # (checks/autologin-off-test.py).
              python3 ${./checks/autologin-off-test.py} ${self}
              # Dictation: writing down while the person talks, cut only in
              # pauses, and the graphics card used only when it has shown
              # it works (checks/dictate-test.py).
              python3 ${./checks/dictate-test.py} ${self}
              # Sona Media Center's Audio Vault part, against a stand-in
              # for the website (checks/audiovault-test.py).
              python3 ${./checks/audiovault-test.py} ${self}
              # Films and Videos: choosing the description track
              # (checks/video-test.py; the part with real files needs
              # ffmpeg and skips itself here).
              python3 ${./checks/video-test.py} ${self}
              # LibriVox, World Radio and the Internet Archive, against
              # stand-ins for the three services (checks/free-sources-test.py).
              python3 ${./checks/free-sources-test.py} ${self}
              # Recording the radio, timed recordings and podcasts that
              # download by themselves, against stand-ins
              # (checks/recording-test.py; the part with real recordings
              # needs ffmpeg and skips itself here).
              python3 ${./checks/recording-test.py} ${self}
              # Spotify, against stand-ins for go-librespot and for Spotify's
              # Web API (checks/spotify-test.py).
              python3 ${./checks/spotify-test.py} ${self}
              # SiriusXM with your own subscription, and the go-between mpv
              # plays it through, against a stand-in for SiriusXM's web
              # player gateway (checks/siriusxm-test.py; the part that plays
              # a locked stream right through needs ffmpeg and skips itself
              # here).
              python3 ${./checks/siriusxm-test.py} ${self}
              # Bandcamp purchases in FLAC, against a stand-in for
              # bandcamp.com and for the web browser (checks/bandcamp-test.py).
              python3 ${./checks/bandcamp-test.py} ${self}
              # Sona Studio's loops and songs: paste, delete, undo, saving,
              # and every loop in every key (checks/studio-test.py; the
              # part with the sound engine is the "studio" check).
              python3 ${./checks/studio-test.py} --model ${self}
              # Sona Studio's word modes, producer, classical and jazz: measures,
              # dynamics, tempo words, chord symbols (checks/studio-words-test.py).
              python3 ${./checks/studio-words-test.py} ${self}
              # Sona Studio's time signatures: bars and beats in 2/4 to 12/8 and
              # across changes of time, the click, song and MIDI files, bars
              # inserted and pasted across a change (checks/studio-meter-test.py).
              python3 ${./checks/studio-meter-test.py} ${self}
              # Sona Studio's tempo changes, markers, quantize and humanize: the
              # tempo maths both ways through changes at once and gradual ones,
              # the song and MIDI files, bars moved, the words of each mode
              # (checks/studio-tempo-test.py).
              python3 ${./checks/studio-tempo-test.py} ${self}
              # Sona Studio's packs of more effects: named the same everywhere,
              # installed or not, how one is installed, the plain names of
              # their effects (checks/studio-effects-test.py; the part with
              # the sound engine is the "studio-effects" check).
              python3 ${./checks/studio-effects-test.py} --model ${self}
              # Sona Studio's packs of more instruments and the sound sets of
              # Real instruments, and every collection of sampled instruments
              # to download: named the same everywhere, licences, checks
              # (checks/studio-instruments-test.py; the part with the sound
              # engine is the "studio-instruments" check).
              python3 ${./checks/studio-instruments-test.py} --model ${self}
              # Sona Studio's genre starter kits: every genre's band and patterns,
              # written in every key, inside each instrument's range, in whole
              # bars of the genre's time (checks/studio-genres-test.py).
              python3 ${./checks/studio-genres-test.py} ${self}
              # Sona Studio's played grooves (the Groove MIDI Dataset): a tiny
              # made-up dataset got through the download job from a local web
              # server, the index, phrases cut at bar lines, every hit as the
              # drummer played it, the drum kits' keys, the words, pasting and
              # the credits (checks/studio-played-grooves-test.py; the part
              # with the sound engine is in the "studio" check).
              python3 ${./checks/studio-played-grooves-test.py} ${self}
              # Sona Studio's timing check of the loop library and its micro
              # edits: the shipped table, corrections applied, ticks and bars,
              # beats and ticks, moving, slipping and trimming clips by the
              # nudge amount (checks/studio-timing-test.py; the analysis and
              # the engine are in the "studio" check).
              python3 ${./checks/studio-timing-test.py} ${self}
              # Sona Studio's mixing: automation (points, curves, words, recording
              # in touch, latch and write), buses, sends, outputs and sidechains,
              # export choices, autosave and backups, renaming and moving tracks,
              # the song file and undo (checks/studio-mix-test.py; the part with
              # the sound engine is in the "studio" check).
              python3 ${./checks/studio-mix-test.py} ${self}
              # Sona Studio's previews with the song: settings, what is said,
              # a bar line or a beat to begin on, the level from the song, the
              # key (checks/studio-preview-test.py; the part with the sound
              # engine is in the "studio" check).
              python3 ${./checks/studio-preview-test.py} ${self}
              # The MIDI tools: the hi-hat roll's timing, velocities and pan
              # points, generators in the key and scale and the same for the
              # same take, transformations that undo each other, variations,
              # the scale, and controllers, pitch bend and program changes in
              # parts, the song file and MIDI files (checks/studio-miditools-test.py;
              # the part with the sound engine is in the "studio" check).
              python3 ${./checks/studio-miditools-test.py} ${self}
              # Sona Studio's one list of commands: the menu bar, Find a
              # command, the key list and the guide made from it agree, every
              # key once, every command does something; View is kept
              # (checks/studio-menus-test.py).
              python3 ${./checks/studio-menus-test.py} ${self}
              # Sona Studio's recording on several tracks at once: arming,
              # inputs and channels, monitoring, punch, pre-roll, takes from
              # loop recording, comps, notes merged or replaced, undo, the song
              # file (checks/studio-recording-test.py; the part with the sound
              # engine is in the "studio" check).
              python3 ${./checks/studio-recording-test.py} ${self}
              # Sona Studio's audio editing: trimming to the playhead, nudging
              # by 10 ms, a sample or a grid step, fade shapes, crossfades,
              # backwards and forwards again, pitch, phase, mono, stretching,
              # strip silence, peaks, sound files brought in, bounce, freeze,
              # the song file and undo (checks/studio-audioedit-test.py; the
              # part with the sound engine is in the "studio" check).
              python3 ${./checks/studio-audioedit-test.py} ${self}
              # Sona Studio's Touch pads: the drum pads of a kit and of an
              # instrument, keys and pads, how loud by where a pad is struck,
              # the notes pad in the song's scale, the XY pad's effects and
              # words, the Touch effects added as one thing to undo, an XY
              # move written as automation (checks/studio-touch-test.py; the
              # part with the sound engine is in the "studio" check).
              python3 ${./checks/studio-touch-test.py} ${self}
              # The Claude Code Window, the Codex Window and the Antigravity
              # Window: what Codex and Antigravity say, against a stand-in
              # Codex app server and a stand-in agy (ACP), turned into what is
              # shown, said and asked (checks/agent-windows-test.py).
              python3 ${./checks/agent-windows-test.py} ${self}
              # The April 1st sounds: on that day only, each sound effect is
              # a moo; Event sounds off still means silence
              # (checks/april-test.py).
              python3 ${./checks/april-test.py} ${self}
              # Play an Address: only web addresses (checks/play-address-test.py).
              python3 ${./checks/play-address-test.py} ${self}
              # Sona Media Center's Show Queue and Crossfade: saving and
              # loading a running order (M3U8), the day's play log, and when
              # and how two songs overlap (checks/show-queue-test.py).
              python3 ${./checks/show-queue-test.py} ${self}
              # Maker Tuning (sona-tune): made-up computers, made-up maker
              # lists and driver files written for the test; pins, Dolby's
              # speaker curve, the equalizer made from it, safe downloading
              # and unpacking (checks/maker-tuning-test.py).
              python3 ${./checks/maker-tuning-test.py} ${self}
              # Apple Music search against a stand-in for Apple's search,
              # and Convert Music (checks/apple-convert-test.py; the part
              # that converts real files needs ffmpeg and skips itself here).
              python3 ${./checks/apple-convert-test.py} ${self}
              # "Install Sona" on the live disc joining Wi-Fi first, against a
              # stand-in nmcli: no card, Wi-Fi off, a wrong password, a
              # network without internet (checks/installer-wifi-test.py).
              python3 ${./checks/installer-wifi-test.py} ${self}
              # Sona Bluetooth Pairing (Carol Weeks's sona-bt-pair): its
              # pairing helper against a made-up Bluetooth service on a
              # private message bus: it registers, says the code aloud, asks,
              # refuses on no and trusts on yes (checks/bt-pair-test.py).
              PATH=${pkgs.dbus}/bin:$PATH \
              GI_TYPELIB_PATH=${lib.makeSearchPath "lib/girepository-1.0" (map (p: p.out) (with pkgs; [ gtk3 glib gdk-pixbuf pango harfbuzz at-spi2-core gobject-introspection ]))} \
                ${pkgs.python3.withPackages (ps: [ ps.pygobject3 ])}/bin/python3 ${./checks/bt-pair-test.py} ${self} \
                ${pkgs.callPackage ./bt-pair.nix { src = sona-bt-pair; }}
              # Apple Music played in Apple's own web player, driven through
              # Firefox's remote control, against a stand-in Firefox
              # (checks/apple-web-test.py; needs Python's websockets), and
              # its smooth endings in Node (checks/apple-mix-test.js).
              PATH=${pkgs.nodejs}/bin:$PATH ${pkgs.python3.withPackages (ps: [ ps.websockets ])}/bin/python3 ${./checks/apple-web-test.py} ${self}
              touch $out
            '';
          # Sona Studio with its real sound engine and Surge XT, and no sound
          # card: songs made by pasting loops are rendered and each loop must
          # start on its bar to the millisecond; every sound must be heard
          # and not too loud; hearing a loop, playing, looping and stopping;
          # the loop library made from a tiny made-up dataset, and recorded
          # loops stretched to the song's tempo on the beat and moved to its
          # key (checks/studio-test.py). Builds the engine, so it is not part of
          # the quick checks GitHub runs on every pull request.
          # Sounds, settings and effects are tried on more than Surge XT: the
          # General MIDI Synth (instruments chosen with a MIDI program), the
          # AVL drum kits, Dexed (its own programs and a VST3 preset file),
          # sfizz (sampled instruments, from made-up SFZ files; 7zz unpacks a
          # made-up 7z download) and the MDA effects are here for this test
          # only. The C compiler builds two made-up
          # plugins, one that crashes and one that never answers when it is
          # looked at, which the engine must skip and name (and whose scan
          # process must not be left running), four that crash while a
          # song plays, when loaded or when given a state, and one that
          # never comes back while it plays: each must be named, and the
          # song must play on without it. VST2: a made-up instrument built
          # here with FST (programs, a setting), one that crashes while it
          # plays and one that crashes when it is looked at, and the real
          # VST2 plugins of ZynAddSubFX and master_me.
          # Then Odin 2 (and its own sounds, made into presets), Vitalium,
          # ZynAddSubFX's programs, DrumGizmo with a made-up recorded kit, and
          # Geonkick with its kits and kicks.
          studio =
            let
              studio = self.packages.x86_64-linux.sona-studio;
              morePlugins = lib.concatStringsSep ":" [ pkgs.x42-gmsynth pkgs.x42-avldrums pkgs.mda_lv2 pkgs.dexed pkgs.sfizz-ui ];
              # Real VST2 plugins (lib/vst), also there as LV2 or VST3.
              vst2Plugins = lib.concatStringsSep ":" [ pkgs.zynaddsubfx pkgs.master_me ];
              # The instruments added on December 10, 2026, as Sona Studio has them.
              newInstruments = lib.concatStringsSep ":" [
                studio.passthru.odin2-vst3 studio.passthru.vitalium studio.passthru.zynaddsubfx-lv2 pkgs.drumgizmo
                studio.passthru.geonkick-lv2
              ];
            in
            pkgs.runCommand "sona-studio-check"
              { nativeBuildInputs = [ pkgs.python3 studio.passthru.ffmpeg-headless pkgs.stdenv.cc pkgs._7zz ]; } ''
              export HOME=$TMPDIR
              python3 ${./checks/studio-test.py} ${studio} ${studio.passthru.surge-xt} --plugins ${morePlugins} \
                --vst2 ${vst2Plugins} --fst ${studio.passthru.fst} --instruments ${newInstruments}
              # Genre starter kits played by the engine: new songs of ten
              # genres rendered, not silent, not clipping, every track heard.
              python3 ${./checks/studio-genres-test.py} --engine ${studio} ${studio.passthru.surge-xt} \
                --plugins ${morePlugins}
              # Played grooves played by the engine: a drummer's off-grid hits,
              # on Sona Studio's own kit and an AVL kit at two tempos, each
              # within a millisecond of where it was played.
              python3 ${./checks/studio-played-grooves-test.py} --engine ${studio} --plugins ${morePlugins}
              # The timing check: the analysis sorts made-up loops of known
              # tempo and start as they are; corrected loops land on the click
              # at three tempos, and a slipped clip begins at the sample
              # expected (checks/studio-timing-test.py).
              ${pkgs.python3.withPackages (ps: [ ps.numpy ])}/bin/python3 ${./checks/studio-timing-test.py} --analysis ${self}
              python3 ${./checks/studio-timing-test.py} --engine ${self} ${studio}
              # Mixing with the engine: automation heard changing over time, a
              # send heard on its bus, a sidechain ducking a track, every kind of
              # sound file read back, a loudness target reached.
              python3 ${./checks/studio-mix-test.py} --engine ${studio} ${studio.passthru.surge-xt}
              # Previews with the song, played in real time and captured: on the
              # song's beat at two tempos, across tempo changes, round marked
              # bars and when changing loops; the level next to the song; a loop
              # heard with the song stopped as before; the key's pitch and noise
              # (checks/studio-preview-test.py).
              python3 ${./checks/studio-preview-test.py} --engine ${self} ${studio}
              # Recording with the engine's made-up inputs: two tracks at once
              # land together, channels of an interface, a punch changes only
              # its bars, loop recording makes takes of the right length on the
              # beats, a comp plays the right takes with crossfades, monitoring
              # goes through the track (checks/studio-recording-test.py).
              python3 ${./checks/studio-recording-test.py} --engine ${self} ${studio} ${studio.passthru.surge-xt}
              # The MIDI tools played: a roll's hits and its pan sweep from the
              # left into the centre, an arpeggio's timing to a millisecond, a
              # part's controller heard (checks/studio-miditools-test.py).
              python3 ${./checks/studio-miditools-test.py} --engine ${studio}
              # Audio editing heard: backwards sample for sample, phase and
              # mono, an octave up, twice as long, fade shapes, a crossfade
              # with no gap or bump, the scan, strip silence, a frozen track
              # that sounds as before (checks/studio-audioedit-test.py).
              python3 ${./checks/studio-audioedit-test.py} --engine ${self} ${studio}
              # The Touch effects of the XY pad: at rest the sound is left alone
              # sample for sample; the filter, the gate, the echo and the beat
              # repeat heard doing what they say; an XY move written as
              # automation heard (checks/studio-touch-test.py).
              python3 ${./checks/studio-touch-test.py} --engine ${studio} ${studio.passthru.surge-xt}
              touch $out
            '';
          # Sona Studio's packs of more effects (sona-studio/effect-packs.nix),
          # with the real sound engine and no sound card: each pack's size,
          # its plugins found, every effect of every pack played on a drum
          # loop without a crash, one a pack plainly changing the sound with
          # its settings named, and installing one played out
          # (checks/studio-effects-test.py). Builds the engine and the
          # packs, so it is not part of the quick checks.
          #     nix build -L .#checks.x86_64-linux.studio-effects
          studio-effects =
            let
              studio = self.packages.x86_64-linux.sona-studio;
              ids = [ "lsp" "calf" "x42" "airwindows" "chow" "zam" "guitar" ];
              packArgs = lib.concatMapStringsSep " " (id:
                let p = self.packages.x86_64-linux."sona-studio-effects-${id}"; in
                "${id}=${p}=${pkgs.closureInfo { rootPaths = [ p ]; }}") ids;
            in
            pkgs.runCommand "sona-studio-effects-check"
              { nativeBuildInputs = [ pkgs.python3 ]; } ''
              export HOME=$TMPDIR
              python3 ${./checks/studio-effects-test.py} --engine ${self} ${studio} ${studio.passthru.surge-xt} ${packArgs}
              touch $out
            '';
          # Sona Studio's packs of more instruments and its sound sets for
          # Real instruments (sona-studio/instrument-packs.nix), with the
          # real sound engine and no sound card: each pack's size, its
          # instruments found, every one (and the first sound of each of its
          # kinds) playing a note, all of them different, their settings
          # named; each sound set playing the Real instruments, not the same
          # as GeneralUser GS; installing one played out
          # (checks/studio-instruments-test.py). Builds the packs.
          #     nix build -L .#checks.x86_64-linux.studio-instruments
          studio-instruments =
            let
              studio = self.packages.x86_64-linux.sona-studio;
              ids = [ "obxd-tal" "string-machine" "helm" "jc303" "synthv1" "gm-fluidr3" "gm-musescore" ];
              packArgs = lib.concatMapStringsSep " " (id:
                let p = self.packages.x86_64-linux."sona-studio-instruments-${id}"; in
                "${id}=${p}=${pkgs.closureInfo { rootPaths = [ p ]; }}") ids;
            in
            pkgs.runCommand "sona-studio-instruments-check"
              { nativeBuildInputs = [ pkgs.python3 ]; } ''
              export HOME=$TMPDIR
              python3 ${./checks/studio-instruments-test.py} --engine ${self} ${studio} ${studio.passthru.surge-xt} ${pkgs.x42-gmsynth} ${packArgs}
              touch $out
            '';
          # Sona's TeamTalk bot (the teamtalk-bot folder: StreamerBot, run by
          # Media Center's TeamTalk Bot page): every file compiles, nothing
          # copy protected can be downloaded, YouTube through yt-dlp, Media
          # Center's control socket and the settings it writes
          # (checks/teamtalk-bot-test.py). It needs BearWare's TeamTalk SDK,
          # which isn't free software: this fetches it from bearware.dk, as a
          # Sona computer does, and it goes nowhere else.
          teamtalk-bot =
            let
              unfree = import nixpkgs { system = "x86_64-linux"; config.allowUnfree = true; };
              sdk = unfree.callPackage ./teamtalk-sdk.nix { };
              bot = unfree.callPackage ./teamtalk-bot/package.nix { teamtalk-sdk = sdk; };
            in
            unfree.runCommand "sona-teamtalk-bot-check" { } ''
              export HOME=$TMPDIR
              export LD_LIBRARY_PATH=${sdk}/lib
              export SONA_LIBMPV=${unfree.mpv-unwrapped}/lib/libmpv.so
              cp -r ${./teamtalk-bot} $TMPDIR/teamtalk-bot
              chmod -R u+w $TMPDIR/teamtalk-bot
              ${bot.passthru.python}/bin/python3 -m compileall -q $TMPDIR/teamtalk-bot > /dev/null
              ${bot.passthru.python}/bin/python3 ${./checks/teamtalk-bot-test.py} \
                ${bot}/share/sona-teamtalk-bot ${self}
              touch $out
            '';
          # The installer's hardware detection, tried on made-up computers:
          # laptops and desktops with one or two graphics chips, old and
          # new NVIDIA cards, virtual machines. What it writes for each
          # must be right, and must be Nix (checks/hardware-test.py).
          hardware = pkgs.runCommand "sona-hardware-check"
            { nativeBuildInputs = [ pkgs.python3 pkgs.nix ]; }
            ''
              export NIX_STATE_DIR=$TMPDIR/nix-state NIX_STORE_DIR=$TMPDIR/nix-store
              export NIX_LOG_DIR=$TMPDIR/nix-log NIX_CONF_DIR=$TMPDIR/nix-conf HOME=$TMPDIR
              python3 ${./checks/hardware-test.py} ${self} --nix
              touch $out
            '';
          # The installer still takes Sona's changes (installer.nix). Each
          # one is fitted to a line of the NixOS installer and stops this
          # build if that line has moved, and the installer that comes out
          # must still be a program Python can read.
          installer = self.nixosConfigurations.sona-iso.pkgs.calamares-nixos-extensions;
        };
    };
}
