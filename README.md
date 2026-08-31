# 🧠 fxm-AIcoach-skill

> **AI has evolved to v4.5. Has your collaboration skill leveled up past 1.0?**

> 🔄 **Current stable release: v2.0.0** — Coach can now review confirmed Codex, Claude Code, and OpenCode sessions on one real-world timeline. [See what changed in each release →](https://github.com/fxm124578/fxm-AIcoach-skill/releases)

<div align="center">

🕵️ **Let AI be YOUR coach for once** | 🔥 **Turn every round of AI rework into a smarter collaboration rule for the next project**

### 🇨🇳 [中文](./README.zh-CN.md) | 🌐 English

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Platform](https://img.shields.io/badge/Platform-Codex%20|%20Claude%20Code%20|%20OpenCode-blue)]()
[![Made with ❤️](https://img.shields.io/badge/Made%20with-%F0%9F%A7%A0%20carbon%20brain-ff69b4)]()

</div>

---

## 🤔 Have You Ever Wondered…

After every project, you review the AI's performance:

> "Why did Claude misunderstand again?"
> "Why does Codex keep going off track?"
> "Is this AI just not smart enough?"

**But have you ever stopped to ask—**

> Maybe it's not the AI.
> Maybe you never made the requirements clear.
> Maybe your feedback confused the AI more than it helped.
> Maybe those "quick little ideas" you threw in mid-build were the real culprit.

🪞 **Everyone's out here debugging AI. But as AI's colleague — shouldn't you let AI debug YOU for once?**

---

## 🎯 What Is Coach

**AI Collaboration Coach** is not a code-writing tool. It's a **mirror** 🪞.

After you finish a project, it digs through your entire chat history with the AI and audits your collaboration across **14 dimensions**:

| 🔍 Dimension | 💬 What It Asks |
|---|---|
| 🗣️ Requirement Clarity | Did you actually explain what you wanted? Or did you make the AI guess? |
| 💬 Feedback Quality | When you said "nah, fix it," the AI was dying inside |
| 🌊 Scope Drift | That "oh btw can you also—" is the real token killer |
| 🐛 AI Failure Root Cause | Really the AI's fault? Or your expression / tool config / workflow setup? |
| 🧠 Blind Spots | Product, users, edge cases, errors… what did you miss? |
| 💸 Prompt Cost | Every useless back-and-forth is burning your quota |
| 📚 Knowledge Gaps | The stuff AI should have known — because you forgot to tell it |
| 🏆 Collaboration Score | A grade for your teamwork with AI. With receipts. |

It delivers an **evidence-based report** — no feelings, no hunches. Every finding comes with an evidence grade: Strong 🟢 / Medium 🟡 / Weak 🔴.

---

## 👤 Who This Is For

Built for **beginner Vibe Coders** 🏄 —

- 🚀 You just shipped your first project with an AI coding tool
- 🤯 The process felt messy, there was a lot of rework, and you're not sure why
- 💡 You want to get better at *directing* AI, not just switching to a stronger model
- 📈 You want your next project to be faster, cheaper on tokens, and less of a grind
- 🧬 **You feel like AI is evolving way too fast, and us carbon-based humans need to keep up**

> 🧬 **Silicon evolves in weeks. Carbon evolves in years. Coach narrows the gap.**

---

## ✨ Before & After

<div align="center">

| 🐢 Without Coach | 🚀 With Coach |
|---|---|
| "AI is so dumb, it messed up again" | "Oh. I never actually said what I wanted." |
| 3-5 rounds of wasted rework every project | Reusable starter prompts. Zero rework from the jump. |
| Can't pinpoint what's going wrong | 14-dimension evidence report. Problems made visible. |
| Lessons rot in chat history | Solidified into AGENTS.md / CLAUDE.md / Skills |
| Tokens going up in flames | **Tastier, faster, fewer tokens** 🔥 |

</div>

---

## 🎬 Three Steps. That's It.

```bash
# 1️⃣ Finish a project (don't review yet — just ship)
"Build me a todo app…"

# 2️⃣ Let Coach do the retro
$coach    # Codex users
/coach    # Claude Code / OpenCode users

# 3️⃣ Read the report, level up, crush the next project 🛫
```

---

## 🧰 Supported Platforms

| Platform | Trigger | Adapter |
|---|---|---|
| 🟢 **Codex** | `$coach` | `scripts/platforms/codex/` |
| 🟣 **Claude Code** | `/coach` | `scripts/platforms/claude-code/` |
| 🔵 **OpenCode** | `/coach` | `scripts/platforms/opencode/` |

---

## 🗂️ Large-project reviews

Coach does not load every session into one context window. It orders real user messages from confirmed sessions across Codex, Claude Code, and OpenCode into a global timeline, then summarizes development phases and compares the original plan with later feedback. It reads an AI reply only at planning, rework, and acceptance checkpoints.

- Timeline artifacts retain timestamps, short previews, and source pointers—not full conversation text.
- Code diffs, tool calls, and full AI transcripts are excluded by default: this is a collaboration review, not a code audit.
- If no project plan is supplied, the earliest explicit planning user message becomes the baseline and the report states that limitation.

---

## 🆕 What changed in v2.0.0

Reviews used to feel like opening chats one by one. Now Coach first places confirmed sessions from the same project on one timeline, then follows how requirements changed and where rework began.

- 🧭 **Cross-platform timeline**: review confirmed Codex, Claude Code, and OpenCode sessions together.
- 🔒 **Less collected, better judgment**: timestamps, short previews, and source pointers are stored by default; you still decide whether to read full content.
- 🧱 **Large projects in stages**: Coach summarizes phases first, then reads supporting evidence at planning, change, and acceptance checkpoints.

Every batch has its full notes in [Releases](https://github.com/fxm124578/fxm-AIcoach-skill/releases). Each release branch is merged back into `main` afterward, so the Git history shows exactly how each capability arrived.

---

## 📦 Installation

Drop the `coach/` directory into your Skills folder:

**Codex**
```bash
cp -r coach ~/.codex/skills/coach
```

**Claude Code / OpenCode**
```bash
cp -r coach ~/.claude/skills/coach/
# or
cp -r coach ~/.opencode/skills/coach/
```

Then trigger it inside your project.

---

## 📊 What a Report Looks Like

Coach generates a structured retrospective:

```
📋 Executive Summary       — Your collaboration level in 3 sentences
🔍 Key Findings            — Each backed by evidence grade + short quotes
📊 Collaboration Scores    — 6 dimensions with scoring anchors
🧠 Thinking Framework      — Pyramid structure, ready for mind-mapping
🛡️ Guardrail Configs       — Drop-in snippets for CLAUDE.md / AGENTS.md
🚀 Reusable Starter Prompts — Copy-paste into your next project
📋 Candidate Rules         — Suggested only, never auto-applied
✅ Areas Checked, No Issues — Transparency. No forced findings.
🔒 Privacy Reminder        — .coach/ probably shouldn't be in Git
```

---

## 🌍 Bilingual by Default

Reports follow the language you used in your session. Chinese 🇨🇳 and English 🇺🇸 both supported natively.

---

## 🗺️ Roadmap

- [ ] More AI coding platforms (Gemini CLI, Copilot CLI)
- [x] Cross-session timeline analysis (Codex, Claude Code, OpenCode)
- [ ] Team collaboration pattern analysis
- [ ] One-click AGENTS.md / CLAUDE.md rule export
- [ ] Web Dashboard for retrospective trends over time

---

## 🤝 Contributing

Found a bug? Have an idea? Issues and PRs welcome!

1. Fork this repo
2. Create your feature branch (`git checkout -b feature/amazing-idea`)
3. Commit your changes (`git commit -m 'Add some amazing idea'`)
4. Push to the branch (`git push origin feature/amazing-idea`)
5. Open a Pull Request

---

---

## 📜 License

MIT © 2026 [浮小木fxm](https://github.com/fxm124578)

---

<div align="center">

### 🧬 Silicon is evolving. Carbon-based humans — don't fall behind.

**Ship first. Retrospect next. Your next project will be tastier, faster, and cheaper on tokens.** 🔥

Made with 🧠 by [浮小木fxm](https://github.com/fxm124578)

</div>
