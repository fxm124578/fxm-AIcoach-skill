# 项目规则

## 事实源与目录

- 本公开仓库是 Coach 的唯一可维护源码与对外发布入口。
- `coach/` 是唯一 canonical skill 实现；修改能力、工作流或隐私规则时只改这里，不复制出第二份可维护源码。
- `README.md` 是 GitHub 默认展示的英文说明；`README.zh-CN.md` 是中文说明。两份都保持现有轻松、直白的产品介绍风格，功能变化时同步更新并保持语言互链。
- `.coach/`、Python 字节码、虚拟环境和构建产物不提交。

## 发布流程

- 每批功能更新使用 `release/vX.Y.Z` 分支，基于 `main` 开发。
- 先推送发布分支，再创建带有用户可读更新内容的 GitHub Release 和同名标签，最后用 `--no-ff` 合并回 `main`。
- Release 标题必须说明用户获得了什么；正文至少包含新增能力、隐私/兼容性影响和验证方式。
- 合并后保留 release 分支、功能提交、标签与 merge commit，作为完整同步历史；不要 squash 或重写已发布历史。

## 验证

- 修改 Python 脚本后，至少运行 `python coach/scripts/discover_sessions.py --help` 和一次临时输出目录的 smoke test。
- 发布前检查 `git diff --check`、工作区状态和 `coach/` 中没有被跟踪的缓存文件。
- 不提交真实 session、访问凭据、token 或其他敏感上下文。
