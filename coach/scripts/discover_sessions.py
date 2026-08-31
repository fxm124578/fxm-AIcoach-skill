#!/usr/bin/env python3
"""Discover AI collaboration sessions for the coach skill.

The script is intentionally conservative:
- Prefer path/workspace matches.
- Use only small text snippets for previews.
- Put records without path evidence in a needs-confirmation bucket.
"""

from __future__ import annotations

import argparse
import shutil
import json
import os
import re
from dataclasses import asdict, dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any


PREVIEW_LINE_LIMIT = 120
PREVIEW_TEXT_LIMIT = 500
CODEX_SCAN_LINE_LIMIT = 400
USER_PREVIEW_COUNT = 3
DEFAULT_READ_SCOPE = "manifest_preview"

APPROVAL_REVIEW_MARKERS = (
    "approval assessment",
    "approvals_reviewer",
    "untrusted evidence",
)


@dataclass
class SessionEntry:
    platform: str
    id: str
    title: str
    time: str
    matched_path: str
    match_reason: str
    preview_summary: str
    source_location: str
    status: str


def normalize_text(value: str) -> str:
    return re.sub(r"[^a-z0-9]+", "", value.lower())


def path_tokens(path: Path) -> list[str]:
    parts = [p for p in path.resolve().parts if p and p not in (path.anchor, "\\", "/")]
    generic = {"users", "administrator", "baidusyncdisk", "vibecoding", "skills"}
    useful = [p for p in parts[-5:] if len(normalize_text(p)) >= 3]
    useful = [p for p in useful if normalize_text(p) not in generic]
    return [normalize_text(p) for p in useful]


def read_text_sample(path: Path, limit: int = PREVIEW_LINE_LIMIT) -> str:
    try:
        lines: list[str] = []
        with path.open("r", encoding="utf-8", errors="ignore") as handle:
            for index, line in enumerate(handle):
                if index >= limit:
                    break
                lines.append(line.rstrip())
        return "\n".join(lines)
    except OSError:
        return ""


def read_jsonl_sample(path: Path, limit: int = PREVIEW_LINE_LIMIT) -> list[dict[str, Any]]:
    records: list[dict[str, Any]] = []
    try:
        with path.open("r", encoding="utf-8", errors="ignore") as handle:
            for index, line in enumerate(handle):
                if index >= limit:
                    break
                try:
                    records.append(json.loads(line))
                except json.JSONDecodeError:
                    continue
    except OSError:
        pass
    return records


def message_text(record: dict[str, Any]) -> tuple[str, str]:
    payload = record.get("payload", {})
    if record.get("type") != "response_item" or not isinstance(payload, dict):
        return "", ""
    if payload.get("type") != "message":
        return "", ""

    role = str(payload.get("role", ""))
    content = payload.get("content", [])
    pieces: list[str] = []
    if isinstance(content, str):
        pieces.append(content)
    elif isinstance(content, list):
        for item in content:
            if isinstance(item, str):
                pieces.append(item)
            elif isinstance(item, dict) and item.get("type") in ("input_text", "output_text", "text"):
                pieces.append(str(item.get("text", "")))
    return role, "\n".join(pieces)


def clean_user_preview(text: str) -> str:
    text = re.sub(r"<environment_context>.*?</environment_context>", "", text, flags=re.S)
    text = re.sub(r"<skill>.*?</skill>", "[skill 内容]", text, flags=re.S)
    text = " ".join(text.split())
    return text[:180]


def is_environment_context(text: str) -> bool:
    return text.lstrip().startswith("<environment_context>")


def is_context_injection(text: str) -> bool:
    stripped = text.lstrip()
    return (
        stripped.startswith("<turn_aborted>")
        or stripped.startswith("# AGENTS.md instructions for")
        or stripped.startswith("The following is the Codex agent history")
    )


def is_approval_review(text: str) -> bool:
    lowered = text.lower()
    if any(marker in lowered for marker in APPROVAL_REVIEW_MARKERS):
        return True
    return "risk_level" in lowered and "outcome" in lowered


def summarize_user_messages(messages: list[str]) -> str:
    previews = [clean_user_preview(message) for message in messages]
    previews = [preview for preview in previews if preview]
    if not previews:
        return "未读取到可用于预览的用户消息片段。"
    return " / ".join(previews[:USER_PREVIEW_COUNT])[:PREVIEW_TEXT_LIMIT]


def codex_session_match(path: Path, project_root: Path) -> tuple[bool, str, str]:
    records = read_jsonl_sample(path, CODEX_SCAN_LINE_LIMIT)
    metadata_signals: list[str] = []
    user_signals: list[str] = []
    preview_messages: list[str] = []
    approval_review_seen = False

    for record in records:
        if record.get("type") == "session_meta":
            payload = record.get("payload", {})
            if isinstance(payload, dict):
                for key in ("cwd", "workspace_roots"):
                    value = payload.get(key)
                    if isinstance(value, str):
                        metadata_signals.append(value)
                    elif isinstance(value, list):
                        metadata_signals.extend(str(item) for item in value)
            continue

        role, text = message_text(record)
        if role != "user" or not text:
            continue
        if is_approval_review(text):
            approval_review_seen = True
        if is_environment_context(text):
            metadata_signals.append(text)
            continue
        if is_context_injection(text):
            continue
        user_signals.append(text)
        preview_messages.append(text)

    metadata_matched, metadata_reason = path_match("\n".join(metadata_signals), project_root)
    user_matched, user_reason = path_match("\n".join(user_signals), project_root)
    preview_summary = summarize_user_messages(preview_messages)

    if approval_review_seen:
        if user_matched and not metadata_matched:
            return False, "疑似审批/安全评估记录，仅因正文提到项目路径，需用户确认。", preview_summary
        return False, "疑似审批/安全评估记录，需用户确认是否相关。", preview_summary
    if metadata_matched:
        if not preview_messages:
            return False, "命中 session metadata / environment context，但未发现真实用户请求片段，需用户确认。", preview_summary
        return True, "命中 session metadata / environment context：" + metadata_reason, preview_summary
    if user_matched:
        return True, "命中用户消息：" + user_reason, preview_summary
    return False, "", preview_summary


def path_match(sample: str, project_root: Path) -> tuple[bool, str]:
    root = str(project_root.resolve())
    normalized_sample = normalize_text(sample)
    normalized_root = normalize_text(root)
    if normalized_root and normalized_root in normalized_sample:
        return True, f"命中完整项目路径：{root}"

    tokens = [token for token in path_tokens(project_root) if token]
    if tokens:
        leaf = normalize_text(project_root.name)
        matched = [token for token in tokens if token in normalized_sample]
        if leaf and leaf in normalized_sample:
            return True, f"命中项目末级目录：{project_root.name}"
        if len(tokens) >= 2 and all(token in normalized_sample for token in tokens[-2:]):
            return True, "命中具体项目路径组合：" + ", ".join(tokens[-2:])
    return False, ""


def load_codex_index(codex_home: Path) -> dict[str, dict[str, str]]:
    index_path = codex_home / "session_index.jsonl"
    result: dict[str, dict[str, str]] = {}
    if not index_path.exists():
        return result
    try:
        with index_path.open("r", encoding="utf-8", errors="ignore") as handle:
            for line in handle:
                try:
                    item = json.loads(line)
                except json.JSONDecodeError:
                    continue
                session_id = str(item.get("id", ""))
                if session_id:
                    result[session_id] = {
                        "title": str(item.get("thread_name", "")),
                        "time": str(item.get("updated_at", "")),
                    }
    except OSError:
        return result
    return result


def discover_codex(project_root: Path, include_unknown: bool = True) -> list[SessionEntry]:
    codex_home = Path.home() / ".codex"
    sessions_dir = codex_home / "sessions"
    if not sessions_dir.exists():
        return []

    index = load_codex_index(codex_home)
    entries: list[SessionEntry] = []
    for path in sessions_dir.rglob("*.jsonl"):
        session_id = ""
        for key in index:
            if key in path.name:
                session_id = key
                break
        if not session_id:
            session_id = path.stem

        matched, reason, preview_summary = codex_session_match(path, project_root)
        metadata = index.get(session_id, {})
        title = metadata.get("title") or path.stem
        time = metadata.get("time") or iso_mtime(path)

        if matched:
            entries.append(
                SessionEntry(
                    platform="codex",
                    id=session_id,
                    title=title,
                    time=time,
                    matched_path=str(project_root.resolve()),
                    match_reason=reason,
                    preview_summary=preview_summary,
                    source_location=str(path),
                    status="matched",
                )
            )
        elif include_unknown:
            match_reason = reason or "未发现项目路径证据，需用户手动确认是否相关。"
            entries.append(
                SessionEntry(
                    platform="codex",
                    id=session_id,
                    title=title,
                    time=time,
                    matched_path="",
                    match_reason=match_reason,
                    preview_summary="路径未确认；未生成正文摘要。",
                    source_location=str(path),
                    status="needs_confirmation",
                )
            )
    return entries


def claude_code_jsonl_messages(path: Path, limit: int = CODEX_SCAN_LINE_LIMIT) -> list[str]:
    """从 Claude Code session JSONL 中提取用户消息文本。"""
    messages: list[str] = []
    try:
        with path.open("r", encoding="utf-8", errors="ignore") as handle:
            for index, line in enumerate(handle):
                if index >= limit:
                    break
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if record.get("type") != "user":
                    continue
                msg = record.get("message", {})
                if not isinstance(msg, dict):
                    continue
                content = msg.get("content", "")
                if isinstance(content, str) and content:
                    messages.append(content)
    except OSError:
        pass
    return messages


def discover_claude_code(project_root: Path, include_unknown: bool = True) -> list[SessionEntry]:
    entries: list[SessionEntry] = []

    # 来源 1：~/.claude/projects/ 下的 session JSONL 文件（主要数据源）
    projects_dir = Path.home() / ".claude" / "projects"
    if projects_dir.exists():
        for proj_dir in projects_dir.iterdir():
            if not proj_dir.is_dir():
                continue
            # 目录名是路径编码，检查是否匹配项目
            dir_sample = proj_dir.name.replace("-", os.sep)
            matched, reason = path_match(dir_sample, project_root)
            if not matched:
                # 也用原始目录名匹配
                matched, reason = path_match(proj_dir.name, project_root)
            if not matched and not include_unknown:
                continue

            # 扫描目录下的 JSONL session 文件
            for jsonl_path in proj_dir.glob("*.jsonl"):
                session_id = jsonl_path.stem
                user_messages = claude_code_jsonl_messages(jsonl_path)
                preview = summarize_user_messages(user_messages)

                if matched:
                    entries.append(
                        SessionEntry(
                            platform="claude-code",
                            id=session_id,
                            title=session_id[:12],
                            time=iso_mtime(jsonl_path),
                            matched_path=str(project_root.resolve()),
                            match_reason=reason,
                            preview_summary=preview,
                            source_location=str(jsonl_path),
                            status="matched",
                        )
                    )
                elif include_unknown:
                    entries.append(
                        SessionEntry(
                            platform="claude-code",
                            id=session_id,
                            title=session_id[:12],
                            time=iso_mtime(jsonl_path),
                            matched_path="",
                            match_reason="项目目录未命中路径，需用户确认。",
                            preview_summary=preview,
                            source_location=str(jsonl_path),
                            status="needs_confirmation",
                        )
                    )

    # 来源 2：旧版 Cache 目录（保留兼容）
    cache_base = Path(os.environ.get("LOCALAPPDATA", "")) / "claude-cli-nodejs" / "Cache"
    if cache_base.exists():
        for path in cache_base.iterdir():
            if not path.is_dir():
                continue
            # 跳过已被来源 1 覆盖的项目目录
            if projects_dir.exists() and any(projects_dir.iterdir()):
                continue
            sample = str(path)
            matched, reason = path_match(sample, project_root)
            if matched or include_unknown:
                entries.append(
                    SessionEntry(
                        platform="claude-code",
                        id=path.name,
                        title=path.name,
                        time=iso_mtime(path),
                        matched_path=str(project_root.resolve()) if matched else "",
                        match_reason=reason if matched else "缓存目录未命中项目路径，需用户确认。",
                        preview_summary="来自旧版 Cache 目录，仅路径匹配。",
                        source_location=str(path),
                        status="matched" if matched else "needs_confirmation",
                    )
                )
    return entries


def discover_opencode(project_root: Path, include_unknown: bool = True) -> list[SessionEntry]:
    base = Path(os.environ.get("APPDATA", "")) / "ai.opencode.desktop"
    if not base.exists():
        return []

    entries: list[SessionEntry] = []
    for path in base.glob("opencode.workspace*.dat"):
        sample = read_text_sample(path, 20) + "\n" + str(path)
        matched, reason = path_match(sample, project_root)
        if matched or include_unknown:
            entries.append(
                SessionEntry(
                    platform="opencode",
                    id=path.stem,
                    title=path.name,
                    time=iso_mtime(path),
                    matched_path=str(project_root.resolve()) if matched else "",
                    match_reason=reason if matched else "workspace 文件未命中项目路径，需用户确认。",
                    preview_summary=sample.replace("\n", " ")[:PREVIEW_TEXT_LIMIT] if matched else "路径未确认；未生成正文摘要。",
                    source_location=str(path),
                    status="matched" if matched else "needs_confirmation",
                )
            )
    return entries


def iso_mtime(path: Path) -> str:
    try:
        timestamp = path.stat().st_mtime
    except OSError:
        timestamp = 0
    return datetime.fromtimestamp(timestamp, timezone.utc).isoformat()


def utc_now() -> datetime:
    return datetime.now(timezone.utc)


def project_slug(project_root: Path) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", project_root.name.lower()).strip("-")
    return slug or "project"


def next_run_id(base_dir: Path, slug: str, now: datetime) -> tuple[str, str, int]:
    date_part = now.strftime("%y%m%d")
    runs_dir = base_dir / "runs"
    runs_dir.mkdir(parents=True, exist_ok=True)
    prefix = f"{date_part}-{slug}-"
    max_seen = 0
    for path in runs_dir.iterdir():
        if not path.is_dir() or not path.name.startswith(prefix):
            continue
        suffix = path.name[len(prefix) :]
        if suffix.isdigit():
            max_seen = max(max_seen, int(suffix))
    sequence = max_seen + 1
    return f"{prefix}{sequence:02d}", date_part, sequence


def write_run_json(
    output_path: Path,
    *,
    run_id: str,
    slug: str,
    project_root: Path,
    created_at: str,
    selected_sessions: list[str],
    read_scope: str,
    report_path: Path,
    manifest_json_path: Path,
    manifest_md_path: Path,
) -> None:
    data = {
        "run_id": run_id,
        "project_slug": slug,
        "project_root": str(project_root.resolve()),
        "created_at": created_at,
        "selected_sessions": selected_sessions,
        "read_scope": read_scope,
        "report_path": str(report_path),
        "manifest_json_path": str(manifest_json_path),
        "manifest_markdown_path": str(manifest_md_path),
    }
    output_path.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")


def write_report_placeholder(path: Path, run_id: str, slug: str) -> None:
    if path.exists():
        return
    lines = [
        "# AI 协作复盘报告",
        "",
        f"- run_id: `{run_id}`",
        f"- project_slug: `{slug}`",
        "- status: 待生成",
        "",
        "此文件是本次复盘报告的预留位置。读取用户确认的 session 后，在这里写入正式报告。",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def update_index(index_path: Path, *, run_id: str, created_at: str, slug: str, read_scope: str, report_path: Path) -> None:
    if index_path.exists():
        existing = index_path.read_text(encoding="utf-8")
    else:
        existing = "# Coach 复盘历史索引\n\n| 时间 | 项目 | Run | 读取范围 | 报告 | 摘要 |\n| --- | --- | --- | --- | --- | --- |\n"

    relative_report = report_path.as_posix()
    row = f"| {created_at} | {slug} | `{run_id}` | {read_scope} | [{report_path.name}]({relative_report}) | 待生成 |\n"
    if f"`{run_id}`" not in existing:
        existing = existing.rstrip() + "\n" + row
    index_path.write_text(existing, encoding="utf-8")


def write_markdown(entries: list[SessionEntry], output_path: Path, project_root: Path) -> None:
    matched = [entry for entry in entries if entry.status == "matched"]
    unknown = [entry for entry in entries if entry.status != "matched"]
    lines = [
        "# Session Manifest",
        "",
        f"Project root: `{project_root.resolve()}`",
        "",
        "说明：勾选前只使用少量片段或元数据预览。读取完整会话前仍需要二次确认。",
        "",
        "## 已按路径匹配",
        "",
    ]
    if not matched:
        lines.append("未发现路径匹配的 session。")
        lines.append("")
    for index, entry in enumerate(matched, 1):
        lines.extend(render_entry(index, entry))

    lines.extend(["## 待确认", ""])
    if not unknown:
        lines.append("没有路径未知的候选记录。")
        lines.append("")
    for index, entry in enumerate(unknown, 1):
        lines.extend(render_entry(index, entry))

    lines.extend(
        [
            "## 隐私提醒",
            "",
            "`.coach/` 可能包含会话标题、路径、摘要或其他敏感信息，默认不建议提交到 Git。",
            "",
        ]
    )
    output_path.write_text("\n".join(lines), encoding="utf-8")


def render_entry(index: int, entry: SessionEntry) -> list[str]:
    return [
        f"### {index}. {entry.title}",
        "",
        f"- platform: `{entry.platform}`",
        f"- id: `{entry.id}`",
        f"- time: `{entry.time}`",
        f"- status: `{entry.status}`",
        f"- match_reason: {entry.match_reason}",
        f"- source_location: `{entry.source_location}`",
        f"- preview_summary: {entry.preview_summary}",
        "",
    ]


def main() -> int:
    parser = argparse.ArgumentParser(description="Discover AI session candidates for coach.")
    parser.add_argument("--project-root", default=".", help="Project root used for path matching.")
    parser.add_argument("--output-dir", default=".coach", help="Base .coach directory for generated run artifacts.")
    parser.add_argument("--run-id", help="Use a specific run id instead of auto-generating YYMMDD-project-slug-NN.")
    parser.add_argument("--project-slug", help="Override the project slug used in run and report names.")
    parser.add_argument("--read-scope", default=DEFAULT_READ_SCOPE, help="Read scope stored in run.json.")
    parser.add_argument(
        "--platform",
        action="append",
        choices=("codex", "claude-code", "opencode"),
        help="Limit discovery to one platform. Repeat to include multiple platforms. Defaults to all.",
    )
    parser.add_argument(
        "--matched-only",
        action="store_true",
        help="Only include records with project path evidence; omit needs-confirmation records.",
    )
    args = parser.parse_args()

    project_root = Path(args.project_root).resolve()
    output_dir = Path(args.output_dir)
    if not output_dir.is_absolute():
        output_dir = project_root / output_dir
    output_dir.mkdir(parents=True, exist_ok=True)
    now = utc_now()
    slug = args.project_slug or project_slug(project_root)
    if args.run_id:
        run_id = args.run_id
        date_part_match = re.match(r"^(\d{6})-", run_id)
        date_part = date_part_match.group(1) if date_part_match else now.strftime("%y%m%d")
        sequence = 0
    else:
        run_id, date_part, sequence = next_run_id(output_dir, slug, now)
    run_dir = output_dir / "runs" / run_id
    run_dir.mkdir(parents=True, exist_ok=False)
    report_name = f"{slug}-report-{date_part}"
    if sequence:
        report_name += f"-{sequence:02d}"
    report_path = run_dir / f"{report_name}.md"

    include_unknown = not args.matched_only
    entries = []
    platforms = set(args.platform or ("codex", "claude-code", "opencode"))
    if "codex" in platforms:
        entries.extend(discover_codex(project_root, include_unknown=include_unknown))
    if "claude-code" in platforms:
        entries.extend(discover_claude_code(project_root, include_unknown=include_unknown))
    if "opencode" in platforms:
        entries.extend(discover_opencode(project_root, include_unknown=include_unknown))
    entries.sort(key=lambda entry: (entry.status != "matched", entry.platform, entry.time), reverse=False)

    json_path = run_dir / "session-manifest.json"
    markdown_path = run_dir / "session-manifest.md"
    json_path.write_text(
        json.dumps([asdict(entry) for entry in entries], ensure_ascii=False, indent=2),
        encoding="utf-8",
    )
    write_markdown(entries, markdown_path, project_root)
    latest_json_path = output_dir / "session-manifest.json"
    latest_markdown_path = output_dir / "session-manifest.md"
    shutil.copyfile(json_path, latest_json_path)
    shutil.copyfile(markdown_path, latest_markdown_path)
    write_report_placeholder(report_path, run_id, slug)
    write_run_json(
        run_dir / "run.json",
        run_id=run_id,
        slug=slug,
        project_root=project_root,
        created_at=now.isoformat(),
        selected_sessions=[],
        read_scope=args.read_scope,
        report_path=report_path,
        manifest_json_path=json_path,
        manifest_md_path=markdown_path,
    )
    update_index(
        output_dir / "index.md",
        run_id=run_id,
        created_at=now.isoformat(),
        slug=slug,
        read_scope=args.read_scope,
        report_path=report_path.relative_to(output_dir),
    )

    matched_count = sum(1 for entry in entries if entry.status == "matched")
    print(f"Wrote {json_path}")
    print(f"Wrote {markdown_path}")
    print(f"Wrote {run_dir / 'run.json'}")
    print(f"Wrote {report_path}")
    print(f"Updated {latest_json_path}")
    print(f"Updated {latest_markdown_path}")
    print(f"Updated {output_dir / 'index.md'}")
    print(f"Matched sessions: {matched_count}; needs confirmation: {len(entries) - matched_count}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
