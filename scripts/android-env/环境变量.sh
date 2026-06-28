#!/bin/sh

export WELLCEE_ANDROID_HOME="$HOME/Downloads/WellceeBot-Android"
export JAVA_HOME="$WELLCEE_ANDROID_HOME/jdk/current"
export ANDROID_HOME="$WELLCEE_ANDROID_HOME/sdk"
export ANDROID_SDK_ROOT="$ANDROID_HOME"
export ANDROID_AVD_HOME="$WELLCEE_ANDROID_HOME/emulator-data"
export APPIUM_HOME="$WELLCEE_ANDROID_HOME/appium/home"
export PATH="$WELLCEE_ANDROID_HOME/node/current/bin:$JAVA_HOME/bin:$ANDROID_HOME/platform-tools:$ANDROID_HOME/emulator:$WELLCEE_ANDROID_HOME/appium/node_modules/.bin:/usr/bin:/bin:/usr/sbin:/sbin"

