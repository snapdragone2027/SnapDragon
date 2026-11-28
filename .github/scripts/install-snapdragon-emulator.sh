#!/usr/bin/env bash
set -euo pipefail

adb start-server
adb wait-for-device

# sys.boot_completed can become 1 before Android's system providers are ready.
# PackageManager needs the Settings provider during install-session creation.
boot_ready=false
stable_checks=0
for attempt in $(seq 1 240); do
  state="$(adb shell getprop sys.boot_completed 2>/dev/null | tr -d '\r' || true)"
  package_service="$(adb shell service check package 2>&1 || true)"
  activity_service="$(adb shell service check activity 2>&1 || true)"
  settings_probe="$(adb shell settings get global device_provisioned 2>&1 || true)"
  package_probe="$(adb shell cmd package list packages 2>&1 | head -n 2 || true)"

  if [[ "$state" == "1" ]] \
    && grep -q "found" <<<"$package_service" \
    && grep -q "found" <<<"$activity_service" \
    && ! grep -Eqi "Can't find service|Exception|Error" <<<"$settings_probe" \
    && ! grep -Eqi "Can't find service|Exception|Failure" <<<"$package_probe"; then
    stable_checks=$((stable_checks + 1))
    if [[ "$stable_checks" -ge 3 ]]; then
      boot_ready=true
      break
    fi
  else
    stable_checks=0
  fi
  sleep 5
done

if [[ "$boot_ready" != "true" ]]; then
  adb logcat -d -b all | tail -n 4000 > emulator-logcat-on-failure.txt || true
  echo "::error::Android 16 booted but its PackageManager/ActivityManager/Settings provider did not become ready."
  exit 1
fi

install_ok=false
for attempt in $(seq 1 3); do
  adb -s emulator-5554 wait-for-device
  if adb -s emulator-5554 install --no-streaming --no-incremental snapdragon_signed.apk; then
    install_ok=true
    break
  fi
  echo "Android 16 install attempt $attempt failed; checking system providers without restarting the ADB server."
  sleep 20
  settings_probe="$(adb shell settings get global device_provisioned 2>&1 || true)"
  package_service="$(adb shell service check package 2>&1 || true)"
  if ! grep -q "found" <<<"$package_service" || grep -Eqi "Can't find service|Exception|Error" <<<"$settings_probe"; then
    stable_checks=0
    for wait_attempt in $(seq 1 60); do
      package_service="$(adb shell service check package 2>&1 || true)"
      settings_probe="$(adb shell settings get global device_provisioned 2>&1 || true)"
      if grep -q "found" <<<"$package_service" && ! grep -Eqi "Can't find service|Exception|Error" <<<"$settings_probe"; then
        stable_checks=$((stable_checks + 1))
        [[ "$stable_checks" -ge 3 ]] && break
      else
        stable_checks=0
      fi
      sleep 5
    done
  fi
done

if [[ "$install_ok" != "true" ]]; then
  adb logcat -d -b all | tail -n 4000 > emulator-logcat-on-failure.txt || true
  echo "::error::Android 16 PackageManager did not complete the signed APK installation."
  exit 1
fi

adb shell pm path com.snapdragon.customer
adb shell monkey -p com.snapdragon.customer 1
sleep 10
if ! adb shell pidof com.snapdragon.customer; then
  adb logcat -d -b all | tail -n 4000 > emulator-logcat-on-failure.txt || true
  echo "::error::SnapDragon installed but did not remain running after launch."
  exit 1
fi

echo "Android 16 emulator installed and launched the signed SnapDragon APK."
