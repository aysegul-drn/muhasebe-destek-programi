@echo off
rem Kullanim: build-apk.bat 192.168.1.20 [http|https]   (varsayilan: https; emulator icin 10.0.2.2 http)
rem Not: Uretim/yayin derlemesinde HTTPS kullanin; capacitor.config.json cleartext=false ile sertlestirilmistir.
if "%1"=="" (echo LAN IP veya domain gerekli: build-apk.bat 192.168.1.20 [http^|https] & exit /b 1)
set SCHEME=%2
if "%SCHEME%"=="" set SCHEME=https
if "%ANDROID_HOME%"=="" if "%ANDROID_SDK_ROOT%"=="" (echo ANDROID_HOME tanimli degil & exit /b 1)
cd /d "%~dp0frontend"
call npm install --no-audit --no-fund
set VITE_API_URL=%SCHEME%://%1:8000
call npm run build
if not exist android call npx cap add android
call npx cap sync android
pushd android & call gradlew.bat assembleDebug & popd
echo APK: frontend\android\app\build\outputs\apk\debug\app-debug.apk
