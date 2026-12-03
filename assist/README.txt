Sona Assist
===========

Sona Assist lets someone using Sona ask a trusted helper to connect to
their computer and fix it from a command line, even when the screen reader
is not talking. The idea comes from SAS, the Stormux Assistance System, by
Storm Dragon (git.stormux.org/storm/sas). SAS-LICENSE.txt is its licence.

The files here
- sona-assist         what the person asking for help runs
                      (what a helper's computer runs is not part of Sona;
                      only helpers have it)
- desk                the help desk, which runs on the help server
- relay.json          where the help server is
- relay_known_hosts   the help server's identity, so nothing can pose as it
- helpers.pub         the helpers' public keys: who may connect when asked
- client_key          the key every Sona computer uses to reach the help
                      desk; see below

About client_key
This key is shared by every Sona computer, and it is here in public ON
PURPOSE: every Sona computer needs it to reach the help desk, so it cannot
be a secret. On the help server it is allowed to do exactly one thing:
open a tunnel on one of twenty ports and hand one short request to the
help desk program. It cannot get a command line, read files or reach
anything else there. It gives no way into anyone's computer: only the
helpers' own keys, which are not here, can do that, and only while that
person has asked for help.

How a session works
1. The person opens Sona Assist (the first button in Sona Manager's Get
   Support category, which Control+Alt+H opens; or sona-assist in a
   terminal), fills in what is wrong, and types their password. It is a
   window with a few fields. With no screen reader running, or when
   Control+Alt+H is pressed twice, the window speaks by itself. On the
   text console, the same is asked as questions.
2. Their computer starts a login service of its own that listens only on
   the computer itself, with the helpers' keys and no others, and opens a
   tunnel from the help server to it.
3. The help desk tells the helpers' computers, which say it aloud.
4. A helper accepts and logs in through the tunnel as the administrator.
   The helper chooses Desktop or Command line. Desktop switches Linda
   Remote on for the person, with a key made for that one time, and asks
   the helper's own Linda to connect, so the helper hears and controls
   the desktop and needs no command line. It goes off with the session.
5. When the person presses Enter, or four hours pass, or the computer is
   restarted, the login service and the tunnel are gone. Nothing is left
   behind: no account, no password, no setting.

Setting up the help server
Copy desk to ~/sona-assist/desk on the server and make it executable. Then
add the public half of client_key to ~/.ssh/authorized_keys there as one
line, starting with these options (the ports must match relay.json):

  restrict,port-forwarding,permitopen="127.0.0.1:9",permitlisten="42200",
  ...one permitlisten for each port...,
  command="/home/NAME/sona-assist/desk client" ssh-ed25519 AAAA...

Becoming a helper
Helpers are people Sona's developer trusts with other people's computers,
so it is by invitation. A helper makes a key of their own, whose public
half is added to helpers.pub here, and gets the helper's program and a
login on the help server from the developer.
