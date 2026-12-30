#!/usr/bin/env bash
# Kullanım: bash build-apk.sh <BILGISAYAR_LAN_IP_VEYA_DOMAIN> [http|https]   (varsayılan: https)
# Not: Üretim/yayın derlemesinde HTTPS kullanın; capacitor.config.json cleartext=false ile sertleştirilmiştir.
# Önkoşul (bir kez): Android Studio (SDK) + JDK 17, ANDROID_HOME tanımlı.
set -e; cd "$(dirname "$0")/frontend"
HOST=${1:?"LAN IP veya domain gerekli: bash build-apk.sh 192.168.1.20 [http|https]"}
SCHEME=${2:-https}
[ -n "$ANDROID_HOME$ANDROID_SDK_ROOT" ] || { echo "ANDROID_HOME tanımlı değil (Android Studio kur)"; exit 1; }
npm install --no-audit --no-fund
VITE_API_URL="${SCHEME}://${HOST}:8000" npm run build
[ -d android ] || npx cap add android
npx cap sync android
(cd android && ./gradlew assembleDebug)
echo "APK: frontend/android/app/build/outputs/apk/debug/app-debug.apk"
