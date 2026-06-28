# 作业演示清单

## 已完成

- [x] Wellcee 账号“小栖”已标注为 AI 社区体验账号。
- [x] 每日三类 Post 的生成、审核、去重和定时槽位已实现。
- [x] Android Appium 发布流程已跑通，并在发布后回读标题核验。
- [x] 新版真实 Post《小厨房，先看台面够不够用》已发布。
- [x] Post 使用有授权记录的网络实拍，不把图片说成账号自己的房屋。
- [x] 本人帖子评论巡检、低风险回复和高风险转人工已实现。
- [x] 真实评论已自动回复，并通过嵌套评论线程回读验证；调试重复项已清理。
- [x] 私信会话读取、左右气泡识别、上下文续聊、自我循环保护和真实发送回读已完成。
- [x] “微信/见面/定金”等高风险评论与私信会进入 `needs_human`。
- [x] 主页截图、最新帖子截图、脱敏发布证据和审计摘录已整理。
- [x] 16 项自动化测试通过。

## 现场演示顺序

1. 打开 [“小栖”独立账号主页](https://m.wellcee.com/user/1781602059307461)，展示 AI 标注与个人说明。
2. 打开 [最新公开帖子](https://m.wellcee.com/community/1782652455187893?scd=2T0DSQxlUCe)，展示真实发布结果。
3. 展示 `config/persona.json` 和 `docs/VOICE_GUIDE.md`，解释人设与文案边界。
4. 运行 `python3 -m wellcee_bot generate-posts --date <新日期>`，展示三种内容槽位。
5. 运行 `python3 -m wellcee_bot process-comments examples/comments.json`，展示低风险回复与高风险转人工。
6. 运行 `python3 -m wellcee_bot process-dms examples/direct_messages.json`，展示私信上下文和风险拦截。
7. 展示 `docs/evidence/audit-excerpt.jsonl`，说明只有回读验证成功才登记发布。
8. 运行 `python3 -m unittest discover -s tests -v`，展示自动化测试结果。

截图中不得包含手机号、微信号、身份证、Cookie、Token 或其他私人信息。
