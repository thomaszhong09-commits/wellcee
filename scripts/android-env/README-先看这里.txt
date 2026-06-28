Wellcee Bot Android 独立环境
==============================

所有大文件都在这个文件夹：
  ~/Downloads/WellceeBot-Android/

目录：
  sdk/             Android SDK、ADB、模拟器与 API 35 镜像
  emulator-data/   WellceeBot_API35 模拟器数据
  jdk/             便携 JDK 17
  node/            便携 Node.js 22
  appium/          Appium Server 与 UiAutomator2 驱动
  WellceeBot-程序/  不依赖 Codex 的 Bot 可执行程序
  logs/            Appium 日志

使用顺序：
  1. 双击“1-启动模拟器.command”
  2. 首次使用时，在模拟器 Play Store 中安装并登录 Wellcee
  3. 双击“2-启动Appium.command”
  4. 双击“3-环境检查.command”确认环境
  5. 评论页面元素完成标定后，再运行“4-启动Bot.command”

注意：
  - Google Play 当前展示的国际版包名是 find.home；参考仓库使用的是旧版/另一渠道包名 wellcee.dream。
  - 安装完成后必须先读取实际包名和页面元素，再更新 Bot 配置，不能假定两版界面相同。
  - 当前 Bot 的公开发布开关仍为关闭状态。
  - Appium 评论巡检会主动阻断，直到完成“小栖自己的帖子评论页”元素标定。
  - 不要直接照搬参考仓库的首页评论逻辑，它是在评论别人的帖子。
