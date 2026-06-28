# Android 独立运行环境

安装位置：`~/Downloads/WellceeBot-Android/`

已完成：

- Temurin JDK 17.0.19
- Node.js 22.23.0 LTS
- Android SDK Command-line Tools 20
- Android Emulator 36.6.11
- Android API 35 Play Store ARM64 镜像
- AVD `WellceeBot_API35`，数据位于可见的 `emulator-data/`
- Appium 3.5.2
- UiAutomator2 7.6.2
- macOS ARM64 WellceeBot 可执行目录

验证结果：Appium Doctor 为 `0 required fixes needed`；Appium 已成功创建 Android 15 会话并控制 `emulator-5554`。

## 当前状态

Wellcee 已安装并登录“小栖”账号。实际包名为 `find.home`，主 Activity 为
`com.renting.activity.MainActivity`。参考仓库使用的 `wellcee.dream` 旧包名不适用。

已校准“我的 → 社区动态 → 本人帖子 → 评论列表 → 指定评论回复”链路。
评论扫描区分顶层评论、嵌套回复与“作者”回复，并用帖子、作者、正文的稳定
指纹去重。代码中的默认值仍是关闭公开动作；本次作业的 `config/runtime.json`
已按用户授权开启低风险发帖、评论回复和私信回复，高风险内容继续转人工。

已校准“消息 → 会话列表 → 会话详情 → 输入并发送”链路。私信扫描区分对方的
左侧气泡和“小栖”的右侧气泡，仅在最新文本来自对方时生成待回复项；发送后
必须在右侧最新气泡看到完全一致的文本才登记成功。

## 可见入口

- `1-启动模拟器.command`
- `2-启动Appium.command`
- `3-环境检查.command`
- `4-启动Bot.command`
- `README-先看这里.txt`
