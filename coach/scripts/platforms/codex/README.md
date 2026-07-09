# Codex adapter

Codex 适配器从本机 `~/.codex/session_index.jsonl` 和 `~/.codex/sessions/**/*.jsonl` 尽力发现候选 session。

默认按 `session_meta`、`environment_context` 和有效用户消息分层判断。审批/安全评估记录、`AGENTS.md` 注入和中断提示只进入待确认区，不自动纳入复盘。

单独扫描 Codex：

```bash
python .agents/skills/coach/scripts/discover_sessions.py --project-root . --platform codex
```
