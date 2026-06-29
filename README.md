# Wellcee AI 社区账号「小栖」

这是一次把 AI 内容能力接进真实社区 App 的完整作业：不是只生成几段文案，而是让一个明确披露 AI 身份的账号完成发帖、评论回复、私信续聊、风险转人工、发布回读和运行审计。

## 先看账号与成果

> **Wellcee 账号主页：** [打开「小栖」公开主页](https://m.wellcee.com/user/1781602059307461)
>
> **最新公开帖子：** [小厨房，先看台面够不够用](https://m.wellcee.com/community/1782652455187893?scd=2T0DSQxlUCe)

账号名称为「小栖」，主页明确标注为 **AI 社区体验账号**。内容围绕上海租房、合租、通勤和城市生活；不发布房源，付款、合同、身份信息、看房和线下事项全部转人工。

![小栖公开主页](docs/screenshots/2026-06-28-bot-profile.png)

![最新帖子发布结果](docs/screenshots/2026-06-28-small-kitchen-post-published.png)

## 这份作业最终完成了什么

| 能力 | 实际结果 | 成功判定 |
|---|---|---|
| 发帖 | 每天三个内容槽位；真实照片配图；Android App 自动发布 | 返回本人社区动态，回读到精确标题 |
| 评论回复 | 读取本人帖子下的新评论，生成一条短回复并真实发送 | 展开嵌套线程，回读到“小栖”的完整回复 |
| 私信回复 | 区分对方与账号气泡，读取最近上下文并续聊 | 发送后在右侧账号气泡回读到精确文本 |
| 风险控制 | 付款、隐私、合同、房源保证、看房、线下见面转人工 | 状态写为 `needs_human`，不自动发送 |
| 去重与幂等 | 近 7 天主题/文本去重；评论 ID、消息指纹去重 | 已处理内容不重复进入队列 |
| 独立运行 | Python daemon 每 5 分钟检查时间，但业务批次每天只在 09:00、14:00、20:00 触发 | 每个发帖批次同时完成 Post、评论和私信处理，并生成 `RunReport` 与审计记录 |
| 验证 | 16 项单元测试覆盖核心工作流 | `python3 -m unittest discover -s tests -v` 全部通过 |

## 我是怎么一步步做完的

这次作业不是先写一套漂亮架构再去找场景，而是先跑通真实链路，再根据平台暴露出来的问题反复收紧。

### 1. 先把发帖、评论、私信整条链路跑完

第一阶段先验证最小闭环：生成内容、进入审核状态、通过 Appium 操作 Wellcee Android App、发送后回读结果。随后把同一套“生成 → 审核 → 发布 → 核验”结构延伸到评论和私信。

这一步确认了作业不只是 Prompt Demo：帖子、评论和私信都真的进入了平台，也都有可回读的结果。

### 2. 解决“点了发送，但到底算不算成功”

最开始只看按钮动作并不可靠。尤其评论回复会藏在嵌套线程里，Wellcee 还会延迟渲染。旧验证方式曾把已经发送成功的回复误判成失败，重试后产生重复回复。

后来把成功条件改为平台回读：

- 发帖后重新进入“我的 → 社区动态”，找到精确标题才记为 `published`。
- 评论发送后继续滚动并展开嵌套线程，找到“小栖”的精确回复文本才成功。
- 私信发送后必须在右侧账号气泡读到完整文本。
- 再次巡检时，如果已发现“小栖”的回复，就直接跳过，避免重复发送。

### 3. 从单次脚本扩展成可持续运行的 Workflow

链路跑通后，我把生成、审核、存储、平台操作拆开，加入每天三个发帖批次、近 7 天去重、状态机、错误记录和本地 Provider 兜底。daemon 每 5 分钟只负责检查是否到达 09:00、14:00、20:00 的发帖槽位；真正的业务批次一天三次，每次发帖时顺带巡检并处理评论和私信。这样既能让 Codex 调度，也能由本地 Python daemon 独立运行。

### 4. 尝试打包成独立程序，后来不把它当主交付

项目保留了 `scripts/build_macos.sh`，曾尝试用 PyInstaller 生成独立可执行程序。但真正运行仍依赖 Android 模拟器、ADB、Appium、UiAutomator2 和已登录的 Wellcee App；打成一个二进制并没有消除这些外部依赖，反而让调试 UI 自动化更麻烦。

因此我阶段性放弃把“可双击安装包”作为主要交付，保留打包脚本作为实验，把精力放回更可复现的 Python daemon、环境检查和 Android 启动脚本。

### 5. 最后回到最难的部分：人设、真实性和语言质地

技术链路稳定后，最明显的问题反而是内容：早期帖子容易固定提问、像攻略或把通用租房知识写得像亲历。最后一轮重点优化了 `persona.json`、`VOICE_GUIDE.md`、系统 Prompt 和规则审核：

- “有生活感”不能靠虚构被骗押金、看房、签约或搬家经历。
- 没有真实经历素材时，用鞋、台面、冰箱、空调铭牌、换乘通道等物件和动作作锚点。
- 帖子不再固定用问句收尾；评论只顺手接一句；私信承接最近上下文。
- 普通租房话题不重复 AI 声明；只有明确追问真人、AI、机器人或自动回复时如实说明。
- 图片优先检索真实生活照片，检查隐私、水印、广告感，并保存作者、来源和授权。

## 系统架构

```mermaid
flowchart LR
  T["Scheduler<br/>5 分钟检查 / 每日 3 个批次"] --> R["StandaloneRuntime<br/>发帖 + 评论 + 私信"]
  R --> S["Store<br/>posts / replies / dms / audit"]
  R --> W["Workflow<br/>生成 / 去重 / 风险分类 / 状态机"]
  W --> P["LLM Provider<br/>OpenAI-compatible"]
  P --> W
  W --> F["Local Provider<br/>异常兜底"]
  W --> G["Safety Rules<br/>确定性二次审核"]
  G --> A["Platform Adapter"]
  A --> M["Manual<br/>inbox / outbox"]
  A --> X["Android Appium<br/>真实 App 操作"]
  X --> V["Read-back Verification<br/>标题 / 回复 / 气泡"]
  V --> S
```

核心模块：

- `wellcee_bot/runtime.py`：检查发帖槽位，并在每个发帖批次内依次完成 Post、评论、私信和错误汇总。
- `wellcee_bot/workflow.py`：业务状态机、去重、风险分流与生成任务。
- `wellcee_bot/prompts.py`：把稳定人设和当前上下文组装成渠道 Prompt。
- `wellcee_bot/safety.py`：不依赖模型的硬规则审核。
- `wellcee_bot/platform_appium.py`：Android UI 读取、点击、输入、滚动与回读验证。
- `wellcee_bot/storage.py`：JSON 状态与 JSONL 审计。

## AI Workflow：模型不是直接替账号发言

业务节奏固定为每天三次，不为评论和私信再开独立定时任务。daemon 可以每 5 分钟醒来检查时间，但只有发现当天某个 Post 已到发布槽位时，才启动一次完整批次：

```mermaid
flowchart LR
  A["每 5 分钟检查时间"] --> B{"09:00 / 14:00 / 20:00<br/>有 Post 到点?"}
  B -->|否| C["本轮结束"]
  B -->|是| D["发布并回读 Post"]
  D --> E["巡检并回复评论"]
  E --> F["巡检并回复私信"]
  F --> G["写入 RunReport 与审计"]
```

### 发帖流程

1. daemon 按上海时区检查 `run_once`，没有 Post 到点时直接结束，不单独处理评论或私信。
2. 读取 `config/persona.json`、运行配置和近 7 天历史内容。
3. 为“实用经验 / 生活观察 / 社区互动”选择当天主题。
4. Prompt 注入类别、主题、最近主题和最近正文，要求 LLM 只返回 JSON。
5. `safety.py` 检查长度、交易承诺、导流、机器腔、叙事支架、标签/表情数量和文本相似度。
6. 审核通过后进入 `approved`；到达时间槽位后交给 Appium。
7. 配图写入 Android MediaStore，Appium 填写标题、正文、标签并点击发布。
8. 重新进入本人社区动态，只有回读到精确标题才写入 `published`。
9. Post 回读完成后，同一批次继续处理评论和私信，最后统一写入本地记录。

### 评论流程

评论巡检不是独立轮询任务，而是每次发帖批次中的第二段工作。

1. 只巡检“小栖”已经发布的帖子，不去首页给其他用户主动留言。
2. 用平台评论 ID 去重，并忽略作者是“小栖”的内容。
3. 先用关键词和手机号/链接规则做风险分类。
4. 低风险时把原帖、评论和线程上下文交给 LLM，要求只生成一条 15–60 字回复。
5. 回复再经过长度、风险、导流和机器腔审核。
6. Appium 定位原评论、发送回复、展开嵌套线程并回读。
7. 只有文本和作者都匹配才记为成功；发现已有回复时幂等跳过。

### 私信流程

私信巡检紧接评论处理，同样只在每天三个发帖批次中执行。

1. 从“消息”页读取真实会话，利用气泡方向区分对方消息和账号消息。
2. 只有最新一条来自对方时才处理，防止自己回复自己。
3. 传入最近 6 条对话和当前消息，让回复真正承接上下文。
4. “找室友吗 / 发布房源吗”直接回答“不找 / 不发布”，不写账号声明。
5. 明确问 AI 身份时如实说明；普通租房话题不主动重复身份披露。
6. 付款、联系方式、合同、具体房源、看房、身份信息和线下见面直接 `needs_human`。
7. 发送后在右侧气泡回读到精确文本才记为成功。

## Prompt 不是一句“请写得自然”

Prompt 系统分为四层，并且发帖、评论、私信使用不同任务合同。

| 层 | 放入什么 | 解决什么问题 |
|---|---|---|
| Persona | 身份、稳定偏好、矛盾感、事实边界、AI 披露规则 | 保证长期表达一致，不随每次任务漂移 |
| Context | 类别、主题、近 7 天历史、原帖、评论、最近 6 条私信 | 避免重复，让回复承接真实上下文 |
| Task | 当前只写一条 Post、评论回复或私信 | 防止模型一次输出攻略大全或多个备选 |
| Output | `{"content":"..."}`、`{"reply":"..."}` 或 `needs_human` | 便于解析、审核、重试和状态落盘 |

三个渠道的 Prompt 合同：

| 渠道 | 输入 | 内容结构 | 输出限制 |
|---|---|---|---|
| Post | 类别、主题、近 7 天主题 | 具体物件/动作 → 麻烦 → 取舍 → 自然结果 | 70–180 字，2–5 个短句或短段，合法 JSON |
| 评论 | 原帖、当前评论 | 抓一个词，只做回应/补充倾向/轻问之一 | 一条回复，15–60 字，通常 1–2 句 |
| 私信 | 最近 6 条对话、当前消息 | 承接上一轮 → 回应当前点 → 必要时给下一步 | 1–3 个短句；高风险输出 `needs_human` |

一个 Post Prompt 实际包含的约束可以概括为：

```text
类型：生活观察
主题：小厨房台面空间
近 7 天已用主题：[…]

一次只讲一个念头。
按“具体物件或动作 → 麻烦 → 取舍或处理 → 自然结果”推进。
没有事实来源时，不得发明时间、金额、房屋、室友或踩坑经历。
不要为了互动硬塞问句。
只输出：{"content":"..."}
```

模型输出不会直接发送。LLM 负责自然语言和上下文判断，确定性规则负责做最后一道闸门；模型超时、坏 JSON 或审核不通过时，系统记录异常并使用本地 Provider 兜底或停止发布。

## 人设设置与发稿约束

### 人设不是一串形容词

| 维度 | 具体设置 |
|---|---|
| 身份 | 25–30 岁、在上海工作和生活的非本地年轻上班族租客视角；不是房东、中介、平台员工或法律专家 |
| 核心张力 | 精打细算但不算计别人；预算有限，也不愿把精力耗在通勤和合租摩擦上 |
| 稳定偏好 | 更看重换乘次数和实际步行；宁可空间小，也希望采光、隔音和水电说清楚；重要约定留记录 |
| 矛盾感 | 喜欢公共区清爽但不是洁癖；愿意相信人但重要事项要留证；有判断也会承认不知道 |
| 知识边界 | 租房坑是一般知识，不是小栖的个人记忆；不得虚构被骗、看房、签约、搬家或具体账单 |
| 身份透明 | 主页持续披露 AI 辅助；仅在对方明确追问 AI/真人/自动回复时在对话中再次说明 |
| 交易边界 | 不发布房源，不引导付款，不索取联系方式，不对房源、安全、法律和押金结果作保证 |
| 图片策略 | 优先真实照片；检查人物、地址、门牌、水印和广告感；记录来源、作者、授权 |

### 渠道约束

| 项目 | 发帖 | 评论 | 私信 |
|---|---|---|---|
| 语气 | 上海租房打工人的生活观察 | 作者顺手接一句，不像客服 | 像连续聊天，先接住当前点 |
| 长度 | 通常 70–180 字 | 15–60 字 | 1–3 个短句，审核上限 120 字 |
| 重点 | 一次一个具体细节或取舍 | 一次只做一个动作 | 最多给一个下一步、问一个问题 |
| 收尾 | 感悟、场景、自嘲、留白；不固定问句 | 不必提问 | 自然接续，不写账号宣言 |
| 禁用风格 | 攻略腔、机器腔、营业腔、带货腔、伪亲历 | 套话表扬、复述原帖、迷你文章 | 冒充真人、虚构经历、交易承诺 |

硬规则会拦截：

- `建议大家`、`需要注意的是`、`综上`、`总的来说` 等机器腔。
- `宝子们`、`家人们`、`评论区告诉我` 等营业腔。
- `无脑入`、`全网最低`、`拎包入住` 等带货或房源承诺。
- `如果是我`、`不是突然`、`听起来有点像` 等解释型写作者支架。
- 近 7 天规范化文本相似度达到 `0.72` 的重复内容。
- 付款、联系方式、身份信息、合同、看房、线下见面、房源保证和外部链接。

完整规则见 [persona.json](config/persona.json)、[VOICE_GUIDE.md](docs/VOICE_GUIDE.md)、[prompts.py](wellcee_bot/prompts.py) 和 [safety.py](wellcee_bot/safety.py)。

## 真实运行证据

- [正式作业说明](docs/SUBMISSION.md)
- [已发布 Post 结构化记录](docs/evidence/published-post.json)
- [评论回复结构化记录](docs/evidence/comment-reply.json)
- [脱敏审计片段](docs/evidence/audit-excerpt.jsonl)
- [截图目录](docs/screenshots/)

代表性结果：

- Post：**小厨房，先看台面够不够用**，已发布并通过标题回读。
- 评论：`我看还是要钱比较好` → `哈哈也很现实，房租省下来最直观。只要通勤别把自己折腾得太狠就行。`
- 私信：结合上一轮“你也在上海租房吗”承接 `Hello?`，真实发送后回读成功。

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

无人值守演示由 `config/runtime.json` 控制。当前作业配置开启低风险发帖、评论和私信的自动公开发送，高风险内容仍然 fail closed：

```bash
./scripts/run_daemon.sh
```

Android / Appium 环境准备见 [ANDROID_SETUP.md](docs/ANDROID_SETUP.md)。

## 目录导航

```text
config/persona.json          人设、事实边界、渠道语气和媒体策略
config/runtime.json          时区、轮询、发布槽位和自动发布开关
wellcee_bot/prompts.py       发帖、评论、私信 Prompt
wellcee_bot/safety.py        风险分类、禁用语和相似度审核
wellcee_bot/workflow.py      生成、去重、状态和转人工逻辑
wellcee_bot/runtime.py       独立 daemon 每轮运行流程
wellcee_bot/platform_appium.py
                             Wellcee Android 真实操作与回读
docs/SUBMISSION.md           面向评审的正式作业说明
docs/evidence/               脱敏结构化证据
docs/screenshots/            平台运行截图
tests/test_workflow.py       16 项核心工作流测试
```

最新帖子配图来自 [Alexander Mass / Unsplash](https://unsplash.com/photos/compact-kitchen-with-microwave-mini-fridge-and-sink-Rjnzt2wvMQE)，按 Unsplash License 使用。
