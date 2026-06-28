#!/bin/sh
set -eu

BASE="$HOME/Downloads/WellceeBot-Android"
. "$BASE/环境变量.sh"

echo "正在启动 WellceeBot_API35，首次启动可能需要几分钟……"
exec "$ANDROID_HOME/emulator/emulator" -avd WellceeBot_API35 -gpu host -no-snapshot-save

