# bbzxyycc/wellcee-bot 参考实现评估

参考仓库：<https://github.com/bbzxyycc/wellcee-bot>

## 值得学习的部分

- 用 Python 调度器代替 Agent 心跳，程序可以独立常驻。
- 用 Appium + UiAutomator2 操作 Android Wellcee，`noReset=true` 保留登录态。
- 发帖链路使用稳定的 Android resource-id，并用 adb 把图片放入相册。
- LLM、内容审核、UI 操作、调度器分层，便于替换模型和平台层。
- 对私信和已处理帖子保存本地状态，降低重复动作概率。

## 没有原样采用的部分

- 其“自动回复评论”会扫描首页并给其他用户的帖子发表评论；作业要求更合理的解释是回复 Bot 自己帖子下的新评论，两者不是同一流程。
- 以帖子标题作为回复去重键会碰撞，也不能区分同一帖子下的多条评论。本项目使用平台评论 ID。
- 点击发送后立即记录成功不够可靠。本项目只有在平台适配器返回 `verified=true` 时才写入 `published`。
- 参考实现自动发送低风险内容且缺少账号级硬上限；本项目的代码默认值为关闭公开动作，本次作业运行配置已由用户明确开启，同时继续对交易、隐私、合同和线下事项 fail closed。
- 参考实现把“每条结尾提问”和大量固定人设经历作为真实感来源，容易形成模板感或虚构经历；本项目允许自然收尾，并限制为可说明的观察、偏好和假设。

## 采用后的架构

```text
StandaloneRuntime
├── Scheduler（每日三槽位 + 评论轮询）
├── Workflow（生成、风险分类、去重、审核）
├── Store（posts/replies/audit）
├── LLM Provider（OpenAI-compatible / 本地兜底）
└── Platform Adapter
    ├── Manual（inbox/outbox，可复现演示）
    └── Android Appium（真实发帖、评论回复与私信回复）
```

当前 Appium 链路只处理“小栖 → 社区动态 → 自己的帖子”下的评论，不扫描首页给其他用户留言。评论回复会展开嵌套线程后再回读，并在发现“小栖”已回复时跳过，避免重复发送。
