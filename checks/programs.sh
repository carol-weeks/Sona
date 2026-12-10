#!/usr/bin/env bash
# checks/programs.sh: reads every one of Sona's own programs, without
# running any of them, and stops with an error if one has a mistake that
# would only show up on someone's computer.
#
#     checks/programs.sh [FOLDER]     the Sona folder; this one if left out
#
# "nix flake check" runs it (flake.nix), and so does GitHub on every pull
# request (.github/workflows/checks.yml). It needs three tools, which
# "nix flake check" brings by itself: python3, pyflakes and shellcheck.
#
# What it looks for:
#   - Python programs that don't parse, or that use a name that isn't
#     there. Python only notices the second kind when it reaches that
#     line, which may be a button nobody pressed while testing.
#   - Shell scripts that shellcheck warns about.
#   - JSON files that aren't valid JSON.
#   - Merge markers ("<<<<<<<") left in a file after two changes met.
#
# A Python program is a file ending in .py, or one whose first line names
# python. A shell script is a file ending in .sh, or one whose first line
# names sh or bash. So a new program is checked without being listed here.

set -u

cd "${1:-$(dirname "$0")/..}" || exit 2

python=()
shell=()
shell_plain=()
json=()
text=()

while IFS= read -r -d '' file; do
  first=""
  IFS= read -r first < "$file" 2>/dev/null || true
  text+=("$file")
  case "$file" in
    *.py) python+=("$file"); continue ;;
    *.sh)
      case "$first" in
        '#!'*) shell+=("$file") ;;
        *) shell_plain+=("$file") ;;   # run as "sh FILE", so it has no first line
      esac
      continue ;;
    *.json) json+=("$file"); continue ;;
  esac
  case "$first" in
    '#!'*python*) python+=("$file") ;;
    '#!'*/sh|'#!'*/sh\ *|'#!'*/bash|'#!'*/bash\ *|'#!'*env\ sh|'#!'*env\ bash) shell+=("$file") ;;
  esac
done < <(find . -type f \
  -not -path './.git/*' -not -path './result*' -not -name '*.pyc' \
  -not -name LICENSE -not -name '*.lock' -not -path './checks/vm-test.py' \
  -not -path './checks/touch-test.py' -not -path './checks/login-test.py' -not -path './checks/braille-test.py' \
  -not -path './checks/kids-test.py' -not -path './checks/desktop-keys-test.py' \
  -not -path './checks/studio-keys-test.py' \
  -not -path './teamtalk-bot/*' -print0 | sort -z)
# (checks/vm-test.py, checks/touch-test.py, checks/login-test.py, checks/braille-test.py, checks/kids-test.py,
# checks/desktop-keys-test.py and checks/studio-keys-test.py are left out: each is the
# script of a test in a virtual machine, and the names it uses without making them, "machine" and
# "subtest", are handed to it by the test. The test's own tools read it
# before they run it.
# teamtalk-bot is left out too: it is StreamerBot's code, written in its own
# style (star imports, a name put in Python's builtins at start-up) and
# with python-mpv's mpv.py, which pyflakes can't follow. The teamtalk-bot
# check in flake.nix compiles every file of it and runs it instead
# (checks/teamtalk-bot-test.py).)

failed=0

echo "Python programs: ${#python[@]}"
if [ "${#python[@]}" -gt 0 ]; then
  # pyflakes also says when a file doesn't parse. Its notes about tidiness
  # (something imported or set and never used) are shown, but don't count
  # as mistakes: they don't break anything.
  notes=$(pyflakes "${python[@]}" 2>&1 || true)
  if [ -n "$notes" ]; then
    echo "$notes"
    serious=$(echo "$notes" | grep -v -E \
      "imported but unused|assigned to but never used|is missing placeholders|redefinition of unused|unable to detect undefined names" || true)
    if [ -n "$serious" ]; then
      echo
      echo "MISTAKES in Python programs:"
      echo "$serious"
      failed=1
    fi
  fi
fi

echo "Shell scripts: $(( ${#shell[@]} + ${#shell_plain[@]} ))"
if [ "${#shell[@]}" -gt 0 ]; then
  shellcheck --severity=warning "${shell[@]}" || failed=1
fi
if [ "${#shell_plain[@]}" -gt 0 ]; then
  shellcheck --severity=warning --shell=sh "${shell_plain[@]}" || failed=1
fi

echo "JSON files: ${#json[@]}"
for file in "${json[@]}"; do
  if ! python3 -c 'import json, sys; json.load(open(sys.argv[1]))' "$file" 2>/dev/null; then
    echo "MISTAKE: $file is not valid JSON."
    failed=1
  fi
done

# Git writes these at the start of a line, followed by a space and a name.
marked=$(grep -l -E '^(<<<<<<<|>>>>>>>) ' "${text[@]}" 2>/dev/null | grep -v -x './checks/programs.sh' || true)
if [ -n "$marked" ]; then
  echo "MISTAKE: merge markers were left in:"
  echo "$marked"
  failed=1
fi

if [ "$failed" -ne 0 ]; then
  echo
  echo "Sona's programs have mistakes. They are listed above."
  exit 1
fi
echo "Sona's programs read cleanly."
