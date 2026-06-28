#!/bin/sh
set -eu

BASE="$HOME/Downloads/WellceeBot-Android"
. "$BASE/环境变量.sh"

echo "Appium 将监听 http://127.0.0.1:4723"
exec "$BASE/appium/node_modules/.bin/appium" --log "$BASE/logs/appium.log"

