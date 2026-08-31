# 🧠 fxm-AIcoach-skill

> **AI 已经卷到 4.5 了，你的协作水平还停留在 1.0 吗？**

> 🔄 **当前稳定版：v2.0.0** —— 现在能把 Codex、Claude Code 和 OpenCode 的已确认会话按真实时间串起来复盘。[查看每次升级带来了什么 →](https://github.com/fxm124578/fxm-AIcoach-skill/releases)

<div align="center">

🕵️ **让 AI 也当一回你的教练** | 🔥 **把每一次返工，变成下一次更聪明的协作规则**

### 🌐 [English](./README.en.md) | 🇨🇳 中文

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Platform](https://img.shields.io/badge/Platform-Codex%20|%20Claude%20Code%20|%20OpenCode-blue)]()
[![Made with ❤️](https://img.shields.io/badge/Made%20with-%F0%9F%A7%A0%20carbon%20brain-ff69b4)]()

</div>

---

## 🤔 你有没有想过……

每次项目做完，你都在复盘 AI 的问题：

> "Claude 怎么又理解错了？"
> "Codex 为什么老是跑偏？"
> "这 AI 是不是不够聪明？"

**但你有没有想过——**

> 也许不是 AI 的问题。
> 也许是你没讲清楚需求。
> 也许你的反馈让 AI 更困惑了。
> 也许中途冒出的"小想法"才是返工的元凶。

🪞 **每个人都在找 AI 的问题。但作为 AI 的同事，你是不是也该让 AI 找找你的问题？**

---

## 🎯 Coach 是什么

**AI Collaboration Coach** 不是帮你写代码的工具，而是一面 **照妖镜** 🪞。

它在你跑完一个项目后，翻遍你和 AI 的聊天记录，用 **14 个维度** 把你的协作方式拆开来看：

| 🔍 检查维度 | 💬 它会问什么 |
|---|---|
| 🗣️ 需求质量 | 你真的讲清楚了吗？还是一开始就在猜？ |
| 💬 反馈质量 | 你说"不对再改改"的时候，AI 内心是崩溃的 |
| 🌊 需求漂移 | 那个"顺便加一下"的需求，才是真正的 token 杀手 |
| 🐛 AI 错误根因 | 真的怪 AI 吗？还是你的表达、工具配置、流程设计出了岔子？ |
| 🧠 思维盲点 | 产品、用户、边界、异常……你漏掉了什么？ |
| 💸 Prompt 成本 | 每一轮无效对话，都在烧你的配额 |
| 📚 知识库缺口 | AI 不知道该知道的，你忘了告诉它的 |
| 🏆 协作评分 | 给你和 AI 的配合打个分，附证据的那种 |

最后它给你输出一份 **证据化报告** ——不是凭感觉下结论，每条发现后面都标着强🟢/中🟡/弱🔴三档证据等级。

---

## 👤 谁是受众

适合所有 **初阶 Vibe Coding 选手** 🏄 ——

- 🚀 你刚刚用 AI Coding 工具跑通了第一个项目
- 🤯 过程有点绕、返工有点多、但不知道问题出在哪
- 💡 你想提升"指挥 AI 的能力"，而不只是换更强的模型
- 📈 你希望下一个项目更快、更省 token、更少返工
- 🧬 **你觉得 AI 进步够快了，碳基人类得跟上**

> 🧬 **硅基进化按周算，碳基进化用年量。Coach 帮你缩短这个差距。**

---

## ✨ 核心卖点

<div align="center">

| 🐢 没有 Coach | 🚀 有了 Coach |
|---|---|
| "AI 好笨，又做错了" | "哦，原来我一开始就没说清楚" |
| 每个项目都有 3-5 轮无效返工 | 下次开局提示词直接复用，零返工起步 |
| 说不清哪里不对劲 | 14 维度证据化报告，问题看得见 |
| 经验烂在聊天记录里 | 沉淀成 AGENTS.md / CLAUDE.md / Skills |
| Token 哗哗地烧 | **更香、更快、更省 token** 🔥 |

</div>

---

## 🎬 三步上车

```bash
# 1️⃣ 跑完一个项目（别复盘，先跑完）
"帮我做一个待办事项 App……"

# 2️⃣ 让 Coach 帮你复盘
$coach    # Codex 用户
/coach    # Claude Code / OpenCode 用户

# 3️⃣ 读报告、提能力、下一个项目起飞 🛫
```

---

## 🧰 支持的平台

| 平台 | 触发方式 | 适配器 |
|---|---|---|
| 🟢 **Codex** | `$coach` | `scripts/platforms/codex/` |
| 🟣 **Claude Code** | `/coach` | `scripts/platforms/claude-code/` |
| 🔵 **OpenCode** | `/coach` | `scripts/platforms/opencode/` |

---

## 🗂️ 大项目怎么复盘

多个 session 不会被一次性塞进上下文。Coach 先把三平台中已确认 session 的**真实用户发言**按精确时间排成全局时间线，再分批归纳开发阶段、对照最初计划与后续反馈；只有在计划、返工和验收节点才补读对应 AI 回复。

- 时间线只保存短预览、时间和原文定位；完整会话正文不写入 `.coach/`。
- 默认不读代码 diff、工具调用或 AI 全文，复盘聚焦协作而非代码审计。
- 没有项目计划文档时，Coach 会以最早的明确规划用户发言作为基线，并说明证据限制。

---

## 🆕 v2.0.0 有什么不一样

以前，复盘更像逐个翻聊天记录；现在，Coach 会先把确认属于同一项目的多平台会话排成一条时间线，再看需求怎么变化、返工从哪里开始。

- 🧭 **跨平台串联**：Codex、Claude Code、OpenCode 的已确认 session 可以一起复盘。
- 🔒 **少拿一点，判断更准一点**：默认只保存时间、短预览和原文定位；完整内容仍由你决定是否读取。
- 🧱 **大项目不再一口吞**：先按阶段整理，再在计划、变更、验收节点补充关键证据。

每一批更新的完整说明都在 [Releases](https://github.com/fxm124578/fxm-AIcoach-skill/releases)；发布后再合并回 `main`，所以你也能顺着 Git 历史看到每次能力是怎么来的。

---

## 📦 安装

将 `coach/` 目录放入你的 Skills 目录中：

**Codex**
```bash
cp -r coach ~/.codex/skills/coach
```

**Claude Code / OpenCode**
```bash
cp -r coach ~/.claude/skills/coach/
# 或
cp -r coach ~/.opencode/skills/coach/
```

然后在项目中触发即可。

---

## 📊 报告长什么样

Coach 输出一份结构化复盘报告，包含：

```
📋 Executive Summary       — 3 句话总结你的协作水平
🔍 关键发现                — 每条附带证据等级和短引
📊 协作评分                — 6 维度 + 评分锚点说明
🧠 相似项目思考框架        — 金字塔结构，可转思维导图
🛡️ AI 协作防护配置        — 可直接写入 CLAUDE.md / AGENTS.md
🚀 可复用开局提示词        — 下次开新项目直接 copy-paste
📋 候选协作规则            — 只推荐，不自动写入
✅ 已检查未发现问题        — 透明，不硬编问题
🔒 隐私提醒               — .coach/ 不建议提交 Git
```

---

## 🗺️ Roadmap

- [ ] 支持更多 AI 编码平台（Gemini CLI、Copilot CLI）
- [x] 跨 session 时间线分析（Codex、Claude Code、OpenCode）
- [ ] 团队协作模式分析
- [ ] 一键导出 AGENTS.md / CLAUDE.md 规则片段
- [ ] Web Dashboard 查看历史复盘趋势

---

## 🤝 贡献

发现问题？有改进想法？欢迎提 Issue 和 PR！

1. Fork 本仓库
2. 创建你的 feature 分支 (`git checkout -b feature/amazing-idea`)
3. Commit 你的改动 (`git commit -m 'Add some amazing idea'`)
4. Push 到分支 (`git push origin feature/amazing-idea`)
5. 打开一个 Pull Request

---

---

## 📜 License

MIT © 2026 [浮小木fxm](https://github.com/fxm124578)

---

<div align="center">

### 🧬 硅基生命在进化，碳基人类别掉队。

**先跑项目，再复盘。下一个项目 —— 更香、更快、更省 token。** 🔥

Made with 🧠 by [浮小木fxm](https://github.com/fxm124578)

</div>
