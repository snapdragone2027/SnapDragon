#!/usr/bin/env bash
set -euo pipefail

# Cloudflare Pages experiment:
# Build the private Android admin APK, but publish only a harmless status page.
# The APK stays inside the ephemeral build workspace and is NOT copied to dist/.

export DEBIAN_FRONTEND=noninteractive
apt-get update -qq
apt-get install -y --no-install-recommends openjdk-17-jdk curl unzip ca-certificates

export JAVA_HOME="$(dirname "$(dirname "$(readlink -f "$(command -v javac)")")")"
export PATH="$JAVA_HOME/bin:$PATH"

GRADLE_VERSION="8.9"
GRADLE_HOME="/tmp/gradle-$GRADLE_VERSION"
if [ ! -x "$GRADLE_HOME/bin/gradle" ]; then
  curl -fsSL "https://services.gradle.org/distributions/gradle-$GRADLE_VERSION-bin.zip" -o /tmp/gradle.zip
  unzip -q /tmp/gradle.zip -d /tmp
  rm -f /tmp/gradle.zip
fi
export PATH="$GRADLE_HOME/bin:$PATH"

ANDROID_HOME="/tmp/android-sdk"
export ANDROID_HOME
export ANDROID_SDK_ROOT="$ANDROID_HOME"
mkdir -p "$ANDROID_HOME/cmdline-tools"
if [ ! -x "$ANDROID_HOME/cmdline-tools/latest/bin/sdkmanager" ]; then
  curl -fsSL "https://dl.google.com/android/repository/commandlinetools-linux-11076708_latest.zip" -o /tmp/android-cmdline-tools.zip
  mkdir -p /tmp/android-tools-unpack
  unzip -q /tmp/android-cmdline-tools.zip -d /tmp/android-tools-unpack
  rm -rf "$ANDROID_HOME/cmdline-tools/latest"
  mv /tmp/android-tools-unpack/cmdline-tools "$ANDROID_HOME/cmdline-tools/latest"
  rm -rf /tmp/android-tools-unpack /tmp/android-cmdline-tools.zip
fi
export PATH="$ANDROID_HOME/platform-tools:$ANDROID_HOME/cmdline-tools/latest/bin:$PATH"

yes | sdkmanager --sdk_root="$ANDROID_HOME" --licenses >/dev/null || true
sdkmanager --sdk_root="$ANDROID_HOME" \
  "platform-tools" \
  "platforms;android-35" \
  "build-tools;35.0.0"

gradle --no-daemon --stacktrace \
  :app:testDebugUnitTest \
  :app:assembleDebug

APK="app/build/outputs/apk/debug/app-debug.apk"
test -s "$APK"

mkdir -p dist
cat > dist/index.html <<'HTML'
<!doctype html>
<html lang="en">
<head><meta charset="utf-8"><meta name="robots" content="noindex,nofollow"><title>SnapDragon Admin Build</title></head>
<body><main><h1>SnapDragon Admin build passed</h1><p>The Android debug APK was built and tested in this temporary build environment. The APK is intentionally not published by this site.</p></main></body>
</html>
HTML

echo "Admin Android tests and debug APK build completed. APK kept out of the public Pages output."
