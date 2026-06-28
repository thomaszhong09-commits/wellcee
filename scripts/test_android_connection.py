from appium import webdriver
from appium.options.android import UiAutomator2Options


options = UiAutomator2Options().load_capabilities({
    "platformName": "Android",
    "appium:automationName": "UiAutomator2",
    "appium:deviceName": "emulator-5554",
    "appium:appPackage": "com.android.settings",
    "appium:appActivity": ".Settings",
    "appium:noReset": True,
})

driver = webdriver.Remote("http://127.0.0.1:4723", options=options)
try:
    print({
        "session_id": driver.session_id,
        "current_package": driver.current_package,
        "device": driver.capabilities.get("deviceName"),
        "platform_version": driver.capabilities.get("platformVersion"),
    })
finally:
    driver.quit()
