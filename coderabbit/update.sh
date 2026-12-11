#!/bin/sh
# Puts the newest CodeRabbit command line version, and its checksum, into
# coderabbit/version.json. Run by the daily refresh
# (.github/workflows/refresh-versions.yml) from the repository's top folder.
# Changes nothing if anything looks wrong.
set -eu
base=https://cli.coderabbit.ai/releases
version=$(curl -fsSL --max-time 30 "$base/latest/VERSION" | tr -d '[:space:]')
case "$version" in
  *[!0-9.]*|"") echo "CodeRabbit: unexpected version '$version', left as it was." >&2; exit 0 ;;
esac
sum=$(curl -fsSL --max-time 30 "$base/$version/SHA256SUMS" \
  | awk '$2 == "./coderabbit-linux-x64.zip" { print $1 }')
case "$sum" in
  ????????????????????????????????????????????????????????????????) ;;
  *) echo "CodeRabbit: no checksum for $version, left as it was." >&2; exit 0 ;;
esac
case "$sum" in *[!0-9a-f]*) echo "CodeRabbit: bad checksum, left as it was." >&2; exit 0 ;; esac
printf '{\n  "version": "%s",\n  "sha256": "%s"\n}\n' "$version" "$sum" > coderabbit/version.json
echo "CodeRabbit command line: $version"
