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
import sqlite3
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


@dataclass
class TimelineEvent:
    """A privacy-preserving index entry; full message text is never persisted."""

    event_id: str
    platform: str
    session_id: str
    timestamp: str
    timestamp_quality: str
    source_pointer: dict[str, Any]
    preview: str
    sequence: int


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
        or stripped.startswith("<skill>")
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
    database = Path.home() / ".local" / "share" / "opencode" / "opencode.db"
    entries: list[SessionEntry] = []
    if database.exists():
        try:
            connection = sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)
            rows = connection.execute(
                """SELECT s.id, s.title, s.time_updated, p.worktree
                   FROM session s JOIN project p ON p.id = s.project_id"""
            ).fetchall()
            connection.close()
            for session_id, title, updated, worktree in rows:
                matched, reason = path_match(str(worktree), project_root)
                if matched or include_unknown:
                    entries.append(
                        SessionEntry(
                            platform="opencode",
                            id=str(session_id),
                            title=str(title) or str(session_id),
                            time=epoch_millis_iso(updated),
                            matched_path=str(project_root.resolve()) if matched else "",
                            match_reason=reason if matched else "OpenCode 项目路径未命中，需用户确认。",
                            preview_summary="OpenCode 文字记录仅在确认后读取。",
                            source_location=str(database),
                            status="matched" if matched else "needs_confirmation",
                        )
                    )
        except (OSError, sqlite3.Error):
            pass
        if entries:
            return entries

    base = Path(os.environ.get("APPDATA", "")) / "ai.opencode.desktop"
    if not base.exists():
        return []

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


def epoch_millis_iso(value: Any) -> str:
    try:
        return datetime.fromtimestamp(int(value) / 1000, timezone.utc).isoformat()
    except (TypeError, ValueError, OSError):
        return ""


def is_real_user_message(text: str) -> bool:
    stripped = text.strip()
    if not stripped or stripped in {"$coach", "/coach", "coach"}:
        return False
    return not (
        is_environment_context(stripped)
        or is_context_injection(stripped)
        or is_approval_review(stripped)
    )


def generic_content_text(content: Any) -> str:
    if isinstance(content, str):
        return content
    if not isinstance(content, list):
        return ""
    pieces: list[str] = []
    for item in content:
        if isinstance(item, str):
            pieces.append(item)
        elif isinstance(item, dict) and item.get("type") in ("text", "input_text", "output_text"):
            pieces.append(str(item.get("text", "")))
    return "\n".join(piece for piece in pieces if piece)


def privacy_preview(text: str) -> str:
    """Keep a useful clue without storing an entire short user message."""
    compact = " ".join(text.split())
    if len(compact) <= 80:
        return f"用户发言（{len(compact)} 字；完整正文仅按需读取）"
    return f"{compact[:80]}…（共 {len(compact)} 字；完整正文仅按需读取）"


def jsonl_events(path: Path, platform: str, session_id: str) -> list[tuple[TimelineEvent, str]]:
    result: list[tuple[TimelineEvent, str]] = []
    try:
        with path.open("r", encoding="utf-8", errors="ignore") as handle:
            for line_number, line in enumerate(handle, 1):
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if platform == "codex":
                    role, text = message_text(record)
                else:
                    message = record.get("message", {})
                    role = str(message.get("role", "")) if isinstance(message, dict) else ""
                    text = generic_content_text(message.get("content", "")) if isinstance(message, dict) else ""
                if role != "user" or not is_real_user_message(text):
                    continue
                timestamp = str(record.get("timestamp", ""))
                quality = "exact" if timestamp else "fallback"
                if not timestamp:
                    timestamp = iso_mtime(path)
                event = TimelineEvent(
                    event_id="",
                    platform=platform,
                    session_id=session_id,
                    timestamp=timestamp,
                    timestamp_quality=quality,
                    source_pointer={"kind": "jsonl", "path": str(path), "line": line_number},
                    preview=privacy_preview(text),
                    sequence=line_number,
                )
                result.append((event, text))
    except OSError:
        pass
    return result


def opencode_events(database: Path, session_id: str) -> list[tuple[TimelineEvent, str]]:
    result: list[tuple[TimelineEvent, str]] = []
    try:
        connection = sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)
        rows = connection.execute(
            "SELECT id, time_created, data FROM message WHERE session_id = ? ORDER BY time_created, id",
            (session_id,),
        ).fetchall()
        for sequence, (message_id, created, data) in enumerate(rows, 1):
            try:
                message = json.loads(data)
            except json.JSONDecodeError:
                continue
            if message.get("role") != "user":
                continue
            parts = connection.execute(
                "SELECT data FROM part WHERE message_id = ? ORDER BY time_created, id", (message_id,)
            ).fetchall()
            text = "\n".join(
                str(part.get("text", ""))
                for (part_data,) in parts
                for part in [json.loads(part_data)]
                if part.get("type") == "text" and part.get("text")
            )
            if not is_real_user_message(text):
                continue
            event = TimelineEvent(
                event_id="",
                platform="opencode",
                session_id=session_id,
                timestamp=epoch_millis_iso(created),
                timestamp_quality="exact" if created else "fallback",
                source_pointer={"kind": "opencode-sqlite", "database": str(database), "message_id": message_id},
                preview=privacy_preview(text),
                sequence=sequence,
            )
            result.append((event, text))
        connection.close()
    except (OSError, sqlite3.Error, json.JSONDecodeError):
        pass
    return result


def event_sort_key(event: TimelineEvent) -> tuple[datetime, str, str, int]:
    try:
        parsed = datetime.fromisoformat(event.timestamp.replace("Z", "+00:00"))
    except ValueError:
        parsed = datetime.min.replace(tzinfo=timezone.utc)
    return parsed, event.platform, event.session_id, event.sequence


def selected_session_entries(run_dir: Path, selections: list[str]) -> list[SessionEntry]:
    manifest_path = run_dir / "session-manifest.json"
    if not manifest_path.exists():
        raise ValueError(f"找不到 run manifest：{manifest_path}")
    entries = [SessionEntry(**item) for item in json.loads(manifest_path.read_text(encoding="utf-8"))]
    requested = set(selections)
    found = [entry for entry in entries if f"{entry.platform}:{entry.id}" in requested]
    missing = requested - {f"{entry.platform}:{entry.id}" for entry in found}
    if missing:
        raise ValueError("session 不在此 run 的 manifest 中：" + ", ".join(sorted(missing)))
    return found


def write_timeline_markdown(events: list[TimelineEvent], path: Path) -> None:
    lines = ["# 用户需求时间线", "", "仅保存短预览与来源定位；完整用户正文不落盘。", ""]
    for event in events:
        lines.extend(
            [
                f"## {event.event_id} · {event.timestamp}",
                "",
                f"- platform: `{event.platform}`",
                f"- session: `{event.session_id}`",
                f"- timestamp_quality: `{event.timestamp_quality}`",
                f"- preview: {event.preview}",
                f"- source_pointer: `{json.dumps(event.source_pointer, ensure_ascii=False)}`",
                "",
            ]
        )
    path.write_text("\n".join(lines), encoding="utf-8")


def write_analysis_placeholders(run_dir: Path, plan_files: list[Path]) -> None:
    source_lines = ["# 计划来源", ""]
    if plan_files:
        source_lines.extend([f"- `{path}`" for path in plan_files])
    else:
        source_lines.append("未指定计划文件；分析时以时间线中最早的明确规划用户发言为基线，并标注此限制。")
    (run_dir / "plan-sources.md").write_text("\n".join(source_lines) + "\n", encoding="utf-8")
    (run_dir / "development-phases.md").write_text(
        "# 开发阶段\n\n按时间线批次归纳阶段；每个判断必须引用 event_id。\n", encoding="utf-8"
    )
    (run_dir / "plan-feedback-ledger.md").write_text(
        "# 计划与反馈对照台账\n\n记录计划基线、后续反馈、影响、证据等级和 event_id。\n", encoding="utf-8"
    )


def prepare_timeline(project_root: Path, output_dir: Path, run_id: str, selections: list[str], plan_files: list[str]) -> int:
    run_dir = output_dir / "runs" / run_id
    entries = selected_session_entries(run_dir, selections)
    extracted: list[tuple[TimelineEvent, str]] = []
    for entry in entries:
        location = Path(entry.source_location)
        if entry.platform in ("codex", "claude-code"):
            extracted.extend(jsonl_events(location, entry.platform, entry.id))
        elif entry.platform == "opencode":
            extracted.extend(opencode_events(location, entry.id))
    extracted.sort(key=lambda item: event_sort_key(item[0]))
    events: list[TimelineEvent] = []
    for index, (event, _) in enumerate(extracted, 1):
        event.event_id = f"event-{index:04d}"
        events.append(event)
    timeline_json = run_dir / "user-timeline.json"
    timeline_md = run_dir / "user-timeline.md"
    timeline_json.write_text(json.dumps([asdict(event) for event in events], ensure_ascii=False, indent=2), encoding="utf-8")
    write_timeline_markdown(events, timeline_md)
    resolved_plans = [Path(value).resolve() if Path(value).is_absolute() else (project_root / value).resolve() for value in plan_files]
    write_analysis_placeholders(run_dir, resolved_plans)
    run_json = run_dir / "run.json"
    metadata = json.loads(run_json.read_text(encoding="utf-8"))
    metadata.update(
        {
            "selected_sessions": selections,
            "read_scope": "user_full_plus_key_ai",
            "user_timeline_path": str(timeline_json),
            "plan_sources_path": str(run_dir / "plan-sources.md"),
            "development_phases_path": str(run_dir / "development-phases.md"),
            "plan_feedback_ledger_path": str(run_dir / "plan-feedback-ledger.md"),
        }
    )
    run_json.write_text(json.dumps(metadata, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"Wrote {timeline_json}")
    print(f"Prepared {len(events)} user events; complete-message text remains in original session storage.")
    return 0


def load_timeline_event(run_dir: Path, event_id: str) -> TimelineEvent:
    events = json.loads((run_dir / "user-timeline.json").read_text(encoding="utf-8"))
    for item in events:
        if item.get("event_id") == event_id:
            return TimelineEvent(**item)
    raise ValueError(f"找不到 event：{event_id}")


def event_text(event: TimelineEvent) -> str:
    pointer = event.source_pointer
    if pointer.get("kind") == "jsonl":
        try:
            line = Path(str(pointer["path"])).read_text(encoding="utf-8", errors="ignore").splitlines()[int(pointer["line"]) - 1]
            record = json.loads(line)
            if event.platform == "codex":
                _, text = message_text(record)
            else:
                message = record.get("message", {})
                text = generic_content_text(message.get("content", "")) if isinstance(message, dict) else ""
            return text if is_real_user_message(text) else ""
        except (OSError, IndexError, ValueError, json.JSONDecodeError):
            return ""
    if pointer.get("kind") == "opencode-sqlite":
        try:
            database = Path(str(pointer["database"]))
            connection = sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)
            rows = connection.execute("SELECT data FROM part WHERE message_id = ? ORDER BY time_created, id", (pointer["message_id"],)).fetchall()
            connection.close()
            return "\n".join(
                str(part.get("text", ""))
                for (data,) in rows
                for part in [json.loads(data)]
                if part.get("type") == "text" and part.get("text")
            )
        except (OSError, sqlite3.Error, json.JSONDecodeError):
            return ""
    return ""


def assistant_reply(event: TimelineEvent) -> str:
    pointer = event.source_pointer
    if pointer.get("kind") == "jsonl":
        try:
            lines = Path(str(pointer["path"])).read_text(encoding="utf-8", errors="ignore").splitlines()
            for line in lines[int(pointer["line"]) :]:
                try:
                    record = json.loads(line)
                except json.JSONDecodeError:
                    continue
                if event.platform == "codex":
                    role, text = message_text(record)
                else:
                    message = record.get("message", {})
                    role = str(message.get("role", "")) if isinstance(message, dict) else ""
                    text = generic_content_text(message.get("content", "")) if isinstance(message, dict) else ""
                if role == "assistant" and text:
                    return text
                if role == "user":
                    break
        except OSError:
            return ""
    elif pointer.get("kind") == "opencode-sqlite":
        try:
            database = Path(str(pointer["database"]))
            connection = sqlite3.connect(database.as_uri() + "?mode=ro", uri=True)
            current = connection.execute("SELECT time_created FROM message WHERE id = ?", (pointer["message_id"],)).fetchone()
            if current:
                rows = connection.execute(
                    "SELECT id, data FROM message WHERE session_id = ? AND time_created >= ? ORDER BY time_created, id",
                    (event.session_id, current[0]),
                ).fetchall()
                for message_id, data in rows:
                    message = json.loads(data)
                    if message.get("role") != "assistant":
                        continue
                    parts = connection.execute("SELECT data FROM part WHERE message_id = ? ORDER BY time_created, id", (message_id,)).fetchall()
                    text = "\n".join(
                        str(part.get("text", ""))
                        for (part_data,) in parts
                        for part in [json.loads(part_data)]
                        if part.get("type") == "text" and part.get("text")
                    )
                    if text:
                        connection.close()
                        return text
            connection.close()
        except (OSError, sqlite3.Error, json.JSONDecodeError):
            return ""
    return ""


def read_timeline_events(run_dir: Path, after_event: str | None, max_events: int, max_chars: int) -> int:
    items = [TimelineEvent(**item) for item in json.loads((run_dir / "user-timeline.json").read_text(encoding="utf-8"))]
    start = 0
    if after_event:
        for index, event in enumerate(items):
            if event.event_id == after_event:
                start = index + 1
                break
        else:
            raise ValueError(f"找不到 event：{after_event}")
    used = 0
    for event in items[start : start + max_events]:
        text = event_text(event)
        remaining = max_chars - used
        if remaining <= 0:
            break
        print(f"## {event.event_id} · {event.timestamp} · {event.platform}:{event.session_id}")
        print(text[:remaining])
        print()
        used += len(text)
    return 0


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
        "# 🧭 AI 协作复盘报告",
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
        "--prepare-timeline",
        action="store_true",
        help="Build a privacy-preserving user-event index for confirmed sessions in an existing run.",
    )
    parser.add_argument(
        "--selected-session",
        action="append",
        default=[],
        help="Confirmed session in platform:session_id form. Repeat for every selected session.",
    )
    parser.add_argument(
        "--plan-file",
        action="append",
        default=[],
        help="Project plan file used as a comparison baseline. Repeat as needed.",
    )
    parser.add_argument("--read-events", action="store_true", help="Print full user text for a bounded timeline batch; do not persist it.")
    parser.add_argument("--after-event", help="Start after this event id when using --read-events.")
    parser.add_argument("--max-events", type=int, default=50, help="Maximum events printed by --read-events.")
    parser.add_argument("--max-chars", type=int, default=24000, help="Maximum total characters printed by --read-events.")
    parser.add_argument("--read-ai-response", help="Print the first textual AI reply after this timeline event; do not persist it.")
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
    if args.prepare_timeline or args.read_events or args.read_ai_response:
        if not args.run_id:
            parser.error("--run-id is required for timeline operations")
        run_dir = output_dir / "runs" / args.run_id
        if args.prepare_timeline:
            if not args.selected_session:
                parser.error("--selected-session is required with --prepare-timeline")
            try:
                return prepare_timeline(project_root, output_dir, args.run_id, args.selected_session, args.plan_file)
            except ValueError as error:
                parser.error(str(error))
        if args.read_events:
            try:
                return read_timeline_events(run_dir, args.after_event, args.max_events, args.max_chars)
            except (OSError, ValueError, json.JSONDecodeError) as error:
                parser.error(str(error))
        try:
            event = load_timeline_event(run_dir, args.read_ai_response)
        except (OSError, ValueError, json.JSONDecodeError) as error:
            parser.error(str(error))
        text = assistant_reply(event)
        if text:
            print(f"## AI reply for {event.event_id} · {event.platform}:{event.session_id}")
            print(text)
        else:
            print("No textual AI reply found for this event.")
        return 0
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
