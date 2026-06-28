#!/bin/sh
set -eu

BASE="$HOME/Downloads/WellceeBot-Android"
. "$BASE/环境变量.sh"

export WELLCEE_ROOT="$HOME/Documents/wellcee"
export WELLCEE_ADAPTER=appium_android

echo "启动独立 Wellcee Bot；数据目录：$WELLCEE_ROOT/data"
exec "$BASE/WellceeBot-程序/WellceeBot" daemon

