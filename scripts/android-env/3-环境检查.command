#!/bin/sh
set -u

BASE="$HOME/Downloads/WellceeBot-Android"
. "$BASE/环境变量.sh"

echo "=== Java ==="
java -version
echo "=== Node / npm ==="
node --version
npm --version
echo "=== Android / ADB ==="
adb version
adb devices
echo "=== AVD ==="
emulator -list-avds
echo "=== Appium ==="
appium --version
appium driver list --installed
echo "=== Bot ==="
WELLCEE_ROOT="$HOME/Documents/wellcee" WELLCEE_ADAPTER=appium_android "$BASE/WellceeBot-程序/WellceeBot" doctor
echo "按回车关闭。"
read _answer

