# OpenCode adapter

OpenCode 适配器从常见 workspace 状态文件尽力发现和项目路径相关的记录。

第一版只做保守路径匹配。如果无法确认路径，记录进入待确认区，等待用户手动选择或导入会话文本。

单独扫描 OpenCode：

```bash
python .agents/skills/coach/scripts/discover_sessions.py --project-root . --platform opencode
```
