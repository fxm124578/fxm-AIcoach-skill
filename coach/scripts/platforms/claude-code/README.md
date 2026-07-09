# Claude Code adapter

Claude Code 适配器从常见缓存目录尽力发现和项目路径相关的记录。

第一版只做保守路径匹配。如果无法确认路径，记录进入待确认区，等待用户手动选择或导入会话文本。

单独扫描 Claude Code：

```bash
python .agents/skills/coach/scripts/discover_sessions.py --project-root . --platform claude-code
```
