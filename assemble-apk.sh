#!/usr/bin/env bash
set -euo pipefail

# Run from the repository root with the current verified APK parts:
#   bash assemble-apk.sh

for part in base.apk.part0 base.apk.part1 base.apk.part2; do
  if [[ ! -f "$part" ]]; then
    echo "Missing required file: $part" >&2
    exit 1
  fi
done

cat base.apk.part0 base.apk.part1 base.apk.part2 > base.apk

expected_size=30413522
actual_size=$(wc -c < base.apk | tr -d ' ')
if [[ "$actual_size" != "$expected_size" ]]; then
  echo "Size check failed: expected $expected_size bytes, got $actual_size" >&2
  rm -f base.apk
  exit 1
fi

expected_sha256="4b21af96d5d33ba856b3cc127ed9ee07e782cae67d8b6e5d0cc670da1ba6d7fb"
actual_sha256=$(sha256sum base.apk | awk '{print $1}')
if [[ "$actual_sha256" != "$expected_sha256" ]]; then
  echo "SHA-256 check failed: $actual_sha256" >&2
  rm -f base.apk
  exit 1
fi

echo "APK assembled and verified: base.apk ($actual_size bytes)"
