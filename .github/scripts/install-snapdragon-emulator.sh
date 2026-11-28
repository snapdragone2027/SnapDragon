#!/usr/bin/env bash
set -euo pipefail

adb start-server
adb wait-for-device

boot_ready=false
for attempt in $(seq 1 180); do
  state="$(adb shell getprop sys.boot_completed 2>/dev/null | tr -d '\r' || true)"
  package_service="$(adb shell service check package 2>&1 || true)"
  if [[ "$state" == "1" ]] && grep -q "found" <<<"$package_service"; then
    boot_ready=true
    break
  fi
  sleep 5
done

if [[ "$boot_ready" != "true" ]]; then
  adb logcat -d -b all | tail -n 2400 > emulator-logcat-on-failure.txt || true
  echo "::error::Android 16 did not finish booting or PackageManager did not become available."
  exit 1
fi

install_ok=false
for attempt in $(seq 1 5); do
  adb reconnect || true
  adb wait-for-device
  if adb shell service check package 2>&1 | grep -q "found" && adb install --no-streaming --no-incremental snapdragon_signed.apk; then
    install_ok=true
    break
  fi
  echo "PackageManager/ADB install attempt $attempt failed; waiting for Android services to recover."
  adb kill-server || true
  sleep 15
  adb start-server
  adb wait-for-device
done

if [[ "$install_ok" != "true" ]]; then
  adb logcat -d -b all | tail -n 2400 > emulator-logcat-on-failure.txt || true
  echo "::error::Android 16 PackageManager remained unavailable; APK installation could not be completed."
  exit 1
fi

adb shell pm path com.snapdragon.customer
adb shell monkey -p com.snapdragon.customer 1
sleep 10
if ! adb shell pidof com.snapdragon.customer; then
  adb logcat -d -b all | tail -n 2400 > emulator-logcat-on-failure.txt || true
  echo "::error::SnapDragon installed but did not remain running after launch."
  exit 1
fi

echo "Android 16 emulator installed and launched the signed SnapDragon APK."
