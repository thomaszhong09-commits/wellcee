# 机器人账号

Wellcee 社区 AI Bot 作业项目。Bot 名称为「小栖」，主页明确标注为 AI 社区体验账号，围绕上海租房、合租、通勤和城市生活发布内容。

## 作业成果

- Wellcee Bot：小栖（AI 社区体验账号）
- [公开账号入口 / 最新帖子](https://m.wellcee.com/community/1782652455187893?scd=2T0DSQxlUCe)
- 最新 Post：**小厨房，先看台面够不够用**
- 已实现：每天三个内容槽位、近 7 天去重、内容审核、评论巡检与回复生成、私信续聊与真实发送、风险转人工、Appium 发布与结果核验、JSONL 审计
- 评论回读会继续展开嵌套线程，并在发现“小栖”已有回复时跳过，避免平台延迟渲染导致重复发送
- 运行方式：既可由 Codex 调度，也可由本地 Python daemon 独立运行

![小栖公开主页](docs/screenshots/2026-06-28-bot-profile.png)

![最新帖子发布结果](docs/screenshots/2026-06-28-small-kitchen-post-published.png)

## Workflow

```mermaid
flowchart TD
  A[定时触发] --> B[读取人设与近 7 天历史]
  B --> C[选择实用经验 / 生活观察 / 社区互动主题]
  C --> D[LLM 生成结构化草稿]
  D --> E[真实性 / 广告导流 / 重复度 / 语气审核]
  E -->|不通过| F[重写或阻断]
  E -->|通过| G[发布队列]
  G --> H[Android Appium 发布]
  H --> I[回读标题并记录链接、时间与审计日志]

  J[巡检本人帖子评论] --> K[读取原帖、评论与对话上下文]
  K --> L{风险分类}
  L -->|低风险| M[生成自然短回复并二次审核]
  L -->|付款 / 隐私 / 合同 / 看房 / 线下| N[needs_human]
  M --> O[发送并回读验证]

  P[巡检私信] --> Q[只处理最新一条对方消息]
  Q --> L
```

## 关键设计

1. **人设与文案分离**：`config/persona.json` 保存稳定身份、偏好、语气和事实边界；`wellcee_bot/prompts.py` 只负责把当前任务组织成 Prompt。
2. **模型与规则分工**：模型负责生成，`wellcee_bot/safety.py` 负责确定性的风险分类、禁用语、长度和相似度检查。
3. **不伪造生活史**：可以使用租房常识，但不能把常见案例写成小栖亲历；网上照片只作配图并保留作者与授权信息。
4. **高风险不自动聊**：付款、联系方式、身份信息、合同、具体房源保证、看房和线下见面进入 `needs_human`。
5. **避免重复与自我循环**：Post 检查近 7 天主题和文本；评论、私信用稳定指纹去重；忽略账号自己的消息气泡。
6. **发布不等于点击按钮**：只有发布后重新进入本人社区动态并找到精确标题，才记为 `published`。

## 快速运行

Python 3.9+：

```bash
python3 -m wellcee_bot init
python3 -m wellcee_bot generate-posts --date 2026-06-29
python3 -m wellcee_bot queue
python3 -m wellcee_bot process-comments examples/comments.json
python3 -m wellcee_bot process-dms examples/direct_messages.json
python3 -m wellcee_bot doctor
python3 -m unittest discover -s tests -v
```

接入兼容 Chat Completions JSON 格式的模型：

```bash
export LLM_API_URL="https://your-provider.example/v1/chat/completions"
export LLM_API_KEY="..."
export LLM_MODEL="your-model"
python3 -m wellcee_bot run-once
```

模型不可用、输出不是合法 JSON 或内容审核失败时，工作流会记录异常并回退到本地 Provider。密钥仅从环境变量读取，不写入仓库或日志。

## 定时自动运行

`config/runtime.json` 定义三个发布窗口：09:00、14:00、20:00。需要无人值守演示时，可显式启用：

```json
{
  "auto_approve_posts": true,
  "auto_publish_posts": true,
  "auto_publish_replies": true,
  "auto_publish_direct_messages": true
}
```

随后运行：

```bash
./scripts/run_daemon.sh
```

当前配置已按本次作业演示开启低风险内容的自动公开发送；高风险内容仍会被规则层拦截并转人工。

## 提交材料

- [最终作业说明](docs/SUBMISSION.md)
- [Bot 人设与语言规则](config/persona.json)
- [详细语言指南](docs/VOICE_GUIDE.md)
- [Android / Appium 环境说明](docs/ANDROID_SETUP.md)
- [脱敏运行证据](docs/evidence/)
- [截图目录](docs/screenshots/)

配图来源：最新帖子使用 [Alexander Mass / Unsplash](https://unsplash.com/photos/compact-kitchen-with-microwave-mini-fridge-and-sink-Rjnzt2wvMQE)，按 Unsplash License 使用。
