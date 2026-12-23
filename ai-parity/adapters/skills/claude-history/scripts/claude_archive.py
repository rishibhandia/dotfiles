#!/usr/bin/env python3
"""Local SQLite FTS5 archive for Claude Code & Claude.ai history, memories, projects, and schedules."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import re
import sqlite3
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Iterable

DEFAULT_DB = Path.home() / ".local/share/claude-archive/history.sqlite"
DEFAULT_CLAUDE_HOME = Path.home() / ".claude"
DEFAULT_CLAUDE_DESKTOP = Path.home() / "Library/Application Support/Claude"

MAX_TURN_CHARS = 12000
SECRET_PATTERNS = [
    re.compile(r"-----BEGIN [A-Z0-9 ]*PRIVATE KEY-----[\s\S]*?-----END [A-Z0-9 ]*PRIVATE KEY-----"),
    re.compile(r"\b(?:sk-[A-Za-z0-9_-]{16,}|sk-ant-[A-Za-z0-9_-]{16,}|ghp_[A-Za-z0-9]{20,}|github_pat_[A-Za-z0-9_]{20,}|xox[baprs]-[A-Za-z0-9-]{16,}|AIza[0-9A-Za-z_-]{30,})\b"),
]
BASE64_BLOB = re.compile(r"(?:data:image/[a-zA-Z0-9.+-]+;base64,)?[A-Za-z0-9+/=]{1500,}")


def sanitize_text(text: str, limit: int = MAX_TURN_CHARS) -> str:
    if not text:
        return ""
    cleaned = BASE64_BLOB.sub("[base64-omitted]", text)
    for pat in SECRET_PATTERNS:
        cleaned = pat.sub("[REDACTED_SECRET]", cleaned)
    cleaned = cleaned.strip()
    if len(cleaned) > limit:
        cleaned = cleaned[:limit] + f"\n...[truncated {len(cleaned) - limit} chars]"
    return cleaned


def iso_mtime(path: Path) -> str:
    return datetime.fromtimestamp(path.stat().st_mtime, tz=timezone.utc).isoformat()


def open_db(db_path: Path, readonly: bool = False) -> sqlite3.Connection:
    if readonly:
        if not db_path.is_file():
            raise SystemExit(f"error: archive DB not found at {db_path}; run `index-code` or `index-web` first")
        conn = sqlite3.connect(f"file:{db_path}?mode=ro", uri=True)
    else:
        db_path.parent.mkdir(parents=True, exist_ok=True)
        conn = sqlite3.connect(str(db_path))
        os.chmod(db_path, 0o600)
        init_schema(conn)
    conn.row_factory = sqlite3.Row
    return conn


def init_schema(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        PRAGMA journal_mode = WAL;
        PRAGMA synchronous = NORMAL;

        CREATE TABLE IF NOT EXISTS messages (
            id TEXT PRIMARY KEY,
            source TEXT NOT NULL,
            project TEXT NOT NULL,
            session_id TEXT NOT NULL,
            session_title TEXT NOT NULL,
            turn_index INTEGER NOT NULL,
            timestamp TEXT NOT NULL,
            role TEXT NOT NULL,
            content TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS memories (
            id TEXT PRIMARY KEY,
            source TEXT NOT NULL,
            project TEXT NOT NULL,
            name TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            content TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS projects (
            id TEXT PRIMARY KEY,
            source TEXT NOT NULL,
            name TEXT NOT NULL,
            description TEXT NOT NULL,
            prompt_template TEXT NOT NULL,
            docs_text TEXT NOT NULL,
            updated_at TEXT NOT NULL
        );

        CREATE TABLE IF NOT EXISTS scheduled_tasks (
            id TEXT PRIMARY KEY,
            source TEXT NOT NULL,
            name TEXT NOT NULL,
            schedule TEXT NOT NULL,
            enabled INTEGER NOT NULL,
            target_path TEXT NOT NULL,
            details_json TEXT NOT NULL
        );

        CREATE VIRTUAL TABLE IF NOT EXISTS messages_fts USING fts5(
            id UNINDEXED, source UNINDEXED, project, session_title, content,
            tokenize='porter unicode61'
        );

        CREATE VIRTUAL TABLE IF NOT EXISTS memories_fts USING fts5(
            id UNINDEXED, source UNINDEXED, project, name, content,
            tokenize='porter unicode61'
        );

        CREATE VIRTUAL TABLE IF NOT EXISTS projects_fts USING fts5(
            id UNINDEXED, source UNINDEXED, name, description, prompt_template, docs_text,
            tokenize='porter unicode61'
        );
        """
    )


def rebuild_fts(conn: sqlite3.Connection) -> None:
    conn.executescript(
        """
        DELETE FROM messages_fts;
        INSERT INTO messages_fts(id, source, project, session_title, content)
            SELECT id, source, project, session_title, content FROM messages;

        DELETE FROM memories_fts;
        INSERT INTO memories_fts(id, source, project, name, content)
            SELECT id, source, project, name, content FROM memories;

        DELETE FROM projects_fts;
        INSERT INTO projects_fts(id, source, name, description, prompt_template, docs_text)
            SELECT id, source, name, description, prompt_template, docs_text FROM projects;
        """
    )


def _extract_claude_code_text(msg_obj: Any) -> str:
    if isinstance(msg_obj, str):
        return msg_obj
    if not isinstance(msg_obj, dict):
        return ""
    content = msg_obj.get("content")
    if isinstance(content, str):
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for item in content:
            if isinstance(item, str):
                parts.append(item)
            elif isinstance(item, dict):
                kind = item.get("type")
                if kind == "text" and isinstance(item.get("text"), str):
                    parts.append(item["text"])
                elif kind == "tool_use" and item.get("name"):
                    # Keep brief tool invocation summary without bulky payloads.
                    parts.append(f"[tool:{item['name']}]")
        return "\n".join(p for p in parts if p.strip())
    return ""


def _friendly_project_name(dirname: str) -> str:
    # Convert -Users-rishi-Code-foo -> ~/Code/foo when recognizable.
    home_prefix = "-" + str(Path.home()).strip("/").replace("/", "-")
    if dirname == home_prefix:
        return "~"
    if dirname.startswith(home_prefix + "-"):
        return "~/" + dirname[len(home_prefix) + 1 :]
    return dirname


def cmd_index_code(args: argparse.Namespace) -> int:
    claude_home = Path(args.claude_home).expanduser()
    desktop_dir = Path(args.claude_desktop).expanduser()
    conn = open_db(Path(args.db).expanduser(), readonly=False)

    mem_count = 0
    msg_count = 0
    plan_count = 0
    sched_count = 0

    projects_root = claude_home / "projects"
    if projects_root.is_dir():
        for proj_dir in sorted(p for p in projects_root.iterdir() if p.is_dir()):
            proj_name = _friendly_project_name(proj_dir.name)

            # 1. Project memories (*.md)
            mem_dir = proj_dir / "memory"
            if mem_dir.is_dir():
                for md in sorted(mem_dir.glob("*.md")):
                    raw = md.read_text(encoding="utf-8", errors="replace")
                    text = sanitize_text(raw, limit=64000)
                    if not text:
                        continue
                    rec_id = f"claude-code:mem:{proj_dir.name}/{md.name}"
                    conn.execute(
                        "INSERT OR REPLACE INTO memories(id, source, project, name, updated_at, content) VALUES (?,?,?,?,?,?)",
                        (rec_id, "claude-code", proj_name, md.name, iso_mtime(md), text),
                    )
                    mem_count += 1

            # 2. Session transcripts (*.jsonl)
            if not args.skip_transcripts:
                for jsonl in sorted(proj_dir.glob("*.jsonl")):
                    session_id = jsonl.stem
                    session_title = ""
                    turn_idx = 0
                    try:
                        with jsonl.open("r", encoding="utf-8", errors="replace") as fh:
                            for line in fh:
                                line = line.strip()
                                if not line:
                                    continue
                                try:
                                    entry = json.loads(line)
                                except json.JSONDecodeError:
                                    continue
                                if not isinstance(entry, dict):
                                    continue
                                etype = entry.get("type")
                                if etype not in ("user", "assistant"):
                                    continue
                                if entry.get("isMeta"):
                                    continue
                                text = sanitize_text(_extract_claude_code_text(entry.get("message")))
                                if not text or text.startswith("[tool:") and "\n" not in text:
                                    continue
                                if not session_title and etype == "user":
                                    session_title = text.splitlines()[0][:120]
                                ts = str(entry.get("timestamp") or iso_mtime(jsonl))
                                rec_id = f"claude-code:{session_id}:{turn_idx}"
                                conn.execute(
                                    "INSERT OR REPLACE INTO messages(id, source, project, session_id, session_title, turn_index, timestamp, role, content) VALUES (?,?,?,?,?,?,?,?,?)",
                                    (rec_id, "claude-code", proj_name, session_id, session_title or session_id, turn_idx, ts, etype, text),
                                )
                                turn_idx += 1
                                msg_count += 1
                    except OSError:
                        continue

    # 3. Plans (~/.claude/plans/*.md) stored as memories under project "plans"
    plans_dir = claude_home / "plans"
    if plans_dir.is_dir():
        for md in sorted(plans_dir.glob("*.md")):
            text = sanitize_text(md.read_text(encoding="utf-8", errors="replace"), limit=64000)
            if not text:
                continue
            rec_id = f"claude-code:plan:{md.name}"
            conn.execute(
                "INSERT OR REPLACE INTO memories(id, source, project, name, updated_at, content) VALUES (?,?,?,?,?,?)",
                (rec_id, "claude-code-plan", "plans", md.name, iso_mtime(md), text),
            )
            plan_count += 1

    # 4. Local Cowork scheduled tasks (~/Library/Application Support/Claude/**/scheduled-tasks.json)
    lams = desktop_dir / "local-agent-mode-sessions"
    if lams.is_dir():
        for st_file in sorted(lams.rglob("scheduled-tasks.json")):
            try:
                payload = json.loads(st_file.read_text(encoding="utf-8"))
            except (OSError, json.JSONDecodeError):
                continue
            for task in payload.get("scheduledTasks", []) if isinstance(payload, dict) else []:
                if not isinstance(task, dict):
                    continue
                tid = str(task.get("id") or hashlib.sha256(json.dumps(task, sort_keys=True).encode()).hexdigest()[:12])
                cron = str(task.get("cronExpression") or task.get("schedule") or "")
                enabled = 1 if task.get("enabled", True) else 0
                fpath = str(task.get("filePath") or "")
                skill_body = ""
                if fpath and Path(fpath).is_file():
                    skill_body = sanitize_text(Path(fpath).read_text(encoding="utf-8", errors="replace"), limit=16000)
                details = {**task, "skill_content": skill_body} if skill_body else task
                conn.execute(
                    "INSERT OR REPLACE INTO scheduled_tasks(id, source, name, schedule, enabled, target_path, details_json) VALUES (?,?,?,?,?,?,?)",
                    (f"cowork-local:{tid}", "cowork-local", tid, cron, enabled, fpath, json.dumps(details, ensure_ascii=False)),
                )
                sched_count += 1

    rebuild_fts(conn)
    conn.commit()
    conn.close()
    print(
        json.dumps(
            {
                "db": str(Path(args.db).expanduser()),
                "memories_indexed": mem_count,
                "plans_indexed": plan_count,
                "messages_indexed": msg_count,
                "scheduled_tasks_indexed": sched_count,
            },
            indent=2,
        )
    )
    return 0


def _iter_export_entries(source_paths: list[Path]) -> Iterable[tuple[str, str, bytes]]:
    """Yield (container_label, rel_path, raw_bytes) for JSON and Markdown files across ZIPs/dirs."""
    for source_path in source_paths:
        if source_path.is_file() and source_path.suffix.lower() == ".zip":
            with zipfile.ZipFile(source_path, "r") as zf:
                for info in sorted(zf.infolist(), key=lambda i: i.filename):
                    if info.is_dir() or info.filename.startswith("__MACOSX/"):
                        continue
                    ext = Path(info.filename).suffix.lower()
                    if ext in (".json", ".md", ".txt"):
                        yield source_path.stem, info.filename, zf.read(info.filename)
        elif source_path.is_dir():
            for f in sorted(source_path.rglob("*")):
                if not f.is_file() or "__MACOSX" in f.parts:
                    continue
                ext = f.suffix.lower()
                if ext == ".zip":
                    yield from _iter_export_entries([f])
                elif ext in (".json", ".md", ".txt"):
                    yield source_path.name, f.relative_to(source_path).as_posix(), f.read_bytes()
        elif source_path.is_file() and source_path.suffix.lower() in (".json", ".md", ".txt"):
            yield source_path.parent.name, source_path.name, source_path.read_bytes()
        else:
            raise SystemExit(f"error: expected a Claude.ai export .zip, directory, or .json/.md file: {source_path}")


def _extract_web_msg_text(msg: dict[str, Any]) -> str:
    if isinstance(msg.get("text"), str) and msg["text"].strip():
        return msg["text"]
    content = msg.get("content")
    if isinstance(content, str) and content.strip():
        return content
    if isinstance(content, list):
        parts: list[str] = []
        for c in content:
            if isinstance(c, str) and c.strip():
                parts.append(c)
            elif isinstance(c, dict):
                if c.get("type") == "text" and isinstance(c.get("text"), str):
                    parts.append(c["text"])
                elif c.get("type") == "tool_use" and c.get("name"):
                    parts.append(f"[tool:{c['name']}]")
        return "\n".join(p for p in parts if p.strip())
    parts_field = msg.get("parts")
    if isinstance(parts_field, list):
        parts = []
        for p in parts_field:
            if isinstance(p, str) and p.strip():
                parts.append(p)
            elif isinstance(p, dict):
                t = p.get("text") or p.get("content")
                if isinstance(t, str) and t.strip():
                    parts.append(t)
        return "\n".join(parts)
    return ""


def _record_audit(
    audit_entries: list[dict[str, Any]],
    container: str,
    rel_path: str,
    status: str,
    raw_items: int,
    ingested: int,
    omitted: int,
    reason: str,
    notes: list[str] | None = None,
) -> None:
    entry: dict[str, Any] = {
        "container": container,
        "file": rel_path,
        "status": status,
        "raw_items": raw_items,
        "ingested": ingested,
        "omitted": omitted,
        "reason": reason,
    }
    if notes:
        entry["notes"] = notes
    audit_entries.append(entry)


def cmd_index_web(args: argparse.Namespace) -> int:
    sources = [Path(p).expanduser() for p in args.export_paths]
    for src in sources:
        if not src.exists():
            raise SystemExit(f"error: export path does not exist: {src}")
    conn = open_db(Path(args.db).expanduser(), readonly=False)

    conv_msgs = 0
    proj_count = 0
    mem_count = 0
    sched_count = 0
    audit_entries: list[dict[str, Any]] = []

    for container, rel_path, raw_bytes in _iter_export_entries(sources):
        fname = Path(rel_path).name
        lower = fname.lower()
        rel_l = rel_path.lower()
        ext = Path(rel_path).suffix.lower()
        container_l = container.lower()

        # 1. Markdown memory wiki exports (e.g. claude-memory-YYYY-MM-DD.zip)
        if ext == ".md":
            text = sanitize_text(raw_bytes.decode("utf-8", errors="replace"), limit=64000)
            if not text:
                _record_audit(audit_entries, container, rel_path, "omitted", 1, 0, 1, "empty markdown file")
                continue
            parts = Path(rel_path).parts
            trimmed = parts[1:] if len(parts) > 1 and parts[0].startswith("claude-memory") else parts
            bucket = trimmed[0] if len(trimmed) > 1 else "profile"
            name = "/".join(trimmed)
            rec_id = f"claude-web:md:{container}:{rel_path}"
            conn.execute(
                "INSERT OR REPLACE INTO memories(id, source, project, name, updated_at, content) VALUES (?,?,?,?,?,?)",
                (rec_id, "claude-web-wiki", f"claude.ai/{bucket}", name, "", text),
            )
            mem_count += 1
            _record_audit(audit_entries, container, rel_path, "ingested", 1, 1, 0, "markdown memory file")
            continue

        if ext != ".json":
            _record_audit(audit_entries, container, rel_path, "omitted", 1, 0, 1, f"unsupported non-JSON/MD extension ({ext})")
            continue
        try:
            data = json.loads(raw_bytes.decode("utf-8", errors="replace"))
        except json.JSONDecodeError as exc:
            _record_audit(audit_entries, container, rel_path, "omitted", 1, 0, 1, f"invalid JSON: {exc}")
            continue

        # 2. Explicitly omit PII / billing / login telemetry
        if "light_metadata" in container_l or lower in ("users.json", "login_history.json", "billing.json", "payments.json"):
            raw_n = len(data) if isinstance(data, list) else (len(data.get("login_events", [])) if isinstance(data, dict) and "login_events" in data else 1)
            _record_audit(audit_entries, container, rel_path, "omitted", raw_n, 0, raw_n, "PII / billing / login telemetry intentionally excluded")
            continue

        # 3. Claude.ai conversations.json (list of conversations)
        if lower == "conversations.json" and isinstance(data, list):
            total_turns = 0
            ing = 0
            omit = 0
            for conv in data:
                if not isinstance(conv, dict):
                    continue
                cid = str(conv.get("uuid") or conv.get("id") or "")
                title = str(conv.get("name") or conv.get("title") or cid or "Untitled")
                proj_label = str(conv.get("project_uuid") or "claude.ai")
                msgs = conv.get("chat_messages") or conv.get("messages") or []
                for idx, msg in enumerate(msgs):
                    total_turns += 1
                    if not isinstance(msg, dict):
                        omit += 1
                        continue
                    sender = msg.get("sender") or msg.get("role")
                    role = "user" if sender in ("human", "user") else "assistant"
                    text = sanitize_text(_extract_web_msg_text(msg))
                    if not text:
                        omit += 1
                        continue
                    ts = str(msg.get("created_at") or conv.get("updated_at") or "")
                    rec_id = f"claude-web:{cid}:{idx}"
                    conn.execute(
                        "INSERT OR REPLACE INTO messages(id, source, project, session_id, session_title, turn_index, timestamp, role, content) VALUES (?,?,?,?,?,?,?,?,?)",
                        (rec_id, "claude-web", proj_label, cid, title, idx, ts, role, text),
                    )
                    conv_msgs += 1
                    ing += 1
            _record_audit(
                audit_entries,
                container,
                rel_path,
                "ingested",
                total_turns,
                ing,
                omit,
                f"{len(data)} conversations; omitted turns had empty text",
            )
            continue

        # 4. Design chats (single dict or list)
        if "design_chat" in container_l or rel_l.startswith("design_chats/"):
            items = data if isinstance(data, list) else ([data] if isinstance(data, dict) else [])
            total_turns = 0
            ing = 0
            for conv in items:
                if not isinstance(conv, dict):
                    continue
                cid = str(conv.get("uuid") or conv.get("id") or "")
                title = str(conv.get("title") or conv.get("name") or cid or "Design Chat")
                for idx, msg in enumerate(conv.get("messages") or []):
                    total_turns += 1
                    text = sanitize_text(_extract_web_msg_text(msg)) if isinstance(msg, dict) else ""
                    if not text:
                        continue
                    role = "user" if msg.get("role") in ("human", "user") else "assistant"
                    conn.execute(
                        "INSERT OR REPLACE INTO messages(id, source, project, session_id, session_title, turn_index, timestamp, role, content) VALUES (?,?,?,?,?,?,?,?,?)",
                        (f"claude-web-design:{cid}:{idx}", "claude-web", "design_chats", cid, title, idx, str(msg.get("created_at") or ""), role, text),
                    )
                    conv_msgs += 1
                    ing += 1
            status = "ingested" if ing else "omitted"
            _record_audit(audit_entries, container, rel_path, status, total_turns, ing, total_turns - ing, "design chat messages" if ing else "0 messages in design chat")
            continue

        # 5. Claude.ai Projects (either projects/<uuid>.json single dict OR projects.json list)
        if "project" in container_l or rel_l.startswith("projects/") or lower == "projects.json":
            if "claude_code_cloud" not in container_l:
                items = data if isinstance(data, list) else ([data] if isinstance(data, dict) and "uuid" in data else [])
                ing = 0
                notes: list[str] = []
                for proj in items:
                    if not isinstance(proj, dict):
                        continue
                    pid = str(proj.get("uuid") or proj.get("id") or hashlib.sha256(json.dumps(proj, sort_keys=True).encode()).hexdigest()[:12])
                    name = str(proj.get("name") or pid)
                    desc = sanitize_text(str(proj.get("description") or ""), limit=8000)
                    prompt_tmpl = sanitize_text(str(proj.get("prompt_template") or proj.get("instructions") or ""), limit=64000)
                    docs = proj.get("docs") or []
                    doc_chunks = []
                    for d in docs:
                        if isinstance(d, dict):
                            d_title = str(d.get("filename") or d.get("name") or "doc")
                            d_body = sanitize_text(str(d.get("content") or ""), limit=64000)
                            if d_body:
                                doc_chunks.append(f"### {d_title}\n{d_body}")
                    docs_text = "\n\n".join(doc_chunks)
                    updated = str(proj.get("updated_at") or proj.get("created_at") or "")
                    conn.execute(
                        "INSERT OR REPLACE INTO projects(id, source, name, description, prompt_template, docs_text, updated_at) VALUES (?,?,?,?,?,?,?)",
                        (f"claude-web:{pid}", "claude-web", name, desc, prompt_tmpl, docs_text, updated),
                    )
                    proj_count += 1
                    ing += 1
                    notes.append(f"{name} (docs={len(docs)}, prompt_chars={len(prompt_tmpl)})")
                _record_audit(audit_entries, container, rel_path, "ingested", len(items), ing, len(items) - ing, "Claude.ai project metadata, instructions, and embedded docs", notes)
                continue

        # 6. Claude.ai Memories (memories/<uuid>.json and memory_files.json)
        if "memor" in container_l or rel_l.startswith("memories/"):
            if isinstance(data, dict) and "memory_files" in data:
                mfiles = data.get("memory_files") or []
                ing = 0
                omit = 0
                for idx, mf in enumerate(mfiles):
                    if not isinstance(mf, dict):
                        omit += 1
                        continue
                    mpath = str(mf.get("path") or f"memory_{idx}.md")
                    text = sanitize_text(str(mf.get("content") or ""), limit=64000)
                    if not text:
                        omit += 1
                        continue
                    bucket = Path(mpath).parts[0] if len(Path(mpath).parts) > 1 else "profile"
                    conn.execute(
                        "INSERT OR REPLACE INTO memories(id, source, project, name, updated_at, content) VALUES (?,?,?,?,?,?)",
                        (f"claude-web:mfile:{mpath}", "claude-web-memory-file", f"claude.ai/{bucket}", mpath, str(mf.get("updated_at") or ""), text),
                    )
                    mem_count += 1
                    ing += 1
                _record_audit(audit_entries, container, rel_path, "ingested", len(mfiles), ing, omit, "Claude.ai memory_files.json entries")
                continue
            elif isinstance(data, dict) and ("conversations_memory" in data or "project_memories" in data):
                raw_n = 0
                ing = 0
                cm = sanitize_text(str(data.get("conversations_memory") or ""), limit=64000)
                if cm:
                    raw_n += 1
                    conn.execute(
                        "INSERT OR REPLACE INTO memories(id, source, project, name, updated_at, content) VALUES (?,?,?,?,?,?)",
                        ("claude-web:conversations_memory", "claude-web", "claude.ai", "conversations_memory.md", "", cm),
                    )
                    mem_count += 1
                    ing += 1
                pmap = data.get("project_memories") or {}
                if isinstance(pmap, dict):
                    for pid, pmem in pmap.items():
                        raw_n += 1
                        text = sanitize_text(str(pmem or ""), limit=64000)
                        if not text:
                            continue
                        conn.execute(
                            "INSERT OR REPLACE INTO memories(id, source, project, name, updated_at, content) VALUES (?,?,?,?,?,?)",
                            (f"claude-web:proj_memory:{pid}", "claude-web-project-memory", f"claude.ai/project/{pid}", f"project-{pid}.md", "", text),
                        )
                        mem_count += 1
                        ing += 1
                _record_audit(audit_entries, container, rel_path, "ingested", raw_n, ing, raw_n - ing, "conversations_memory + per-project memories")
                continue

        # 7. Claude Code Cloud batch ZIP (routines, channel memories, messages, transcripts, agents, project_files, routine_runs)
        if "claude_code_cloud" in container_l or rel_l.startswith("claude_code_cloud/"):
            items = data.get("claude_code_cloud", []) if isinstance(data, dict) else (data if isinstance(data, list) else [])
            if lower == "routines.json":
                ing = 0
                withheld: list[str] = []
                for idx, r in enumerate(items):
                    if not isinstance(r, dict):
                        continue
                    rid = str(r.get("routine_id") or r.get("id") or f"routine-{idx}")
                    name = str(r.get("name") or rid)
                    sched_obj = r.get("schedule") or {}
                    sched = str(sched_obj.get("cron") or sched_obj.get("run_once_at") or "") if isinstance(sched_obj, dict) else str(sched_obj)
                    enabled = 1 if r.get("enabled", False) else 0
                    if r.get("prompt_withheld"):
                        withheld.append(f"{name} (enabled={bool(enabled)}, schedule={sched!r})")
                    conn.execute(
                        "INSERT OR REPLACE INTO scheduled_tasks(id, source, name, schedule, enabled, target_path, details_json) VALUES (?,?,?,?,?,?,?)",
                        (f"claude-code-cloud:{rid}", "claude-code-cloud", name, sched, enabled, rel_path, sanitize_text(json.dumps(r, ensure_ascii=False), limit=128000)),
                    )
                    sched_count += 1
                    ing += 1
                reason = "cloud routines (prompts & schedules)"
                if withheld:
                    reason += f"; {len(withheld)} routine(s) had prompt_withheld=True by Anthropic"
                _record_audit(audit_entries, container, rel_path, "ingested", len(items), ing, 0, reason, withheld)
                continue

            if lower == "channel_memory_files.json":
                ing = 0
                omit = 0
                for idx, mf in enumerate(items):
                    if not isinstance(mf, dict):
                        omit += 1
                        continue
                    mpath = str(mf.get("path") or f"channel_mem_{idx}.md")
                    text = sanitize_text(str(mf.get("content") or ""), limit=64000)
                    if not text:
                        omit += 1
                        continue
                    conn.execute(
                        "INSERT OR REPLACE INTO memories(id, source, project, name, updated_at, content) VALUES (?,?,?,?,?,?)",
                        (f"claude-cloud:cmem:{idx}:{mpath}", "claude-code-cloud-memory", "claude-code-cloud", mpath, str(mf.get("updated_at") or ""), text),
                    )
                    mem_count += 1
                    ing += 1
                _record_audit(audit_entries, container, rel_path, "ingested", len(items), ing, omit, "Claude Code Cloud channel memory files")
                continue

            if rel_l.endswith("channels/messages.json"):
                ing = 0
                omit = 0
                for idx, m in enumerate(items):
                    if not isinstance(m, dict):
                        omit += 1
                        continue
                    text = sanitize_text(str(m.get("text") or ""))
                    if not text:
                        omit += 1
                        continue
                    mid = str(m.get("message_id") or idx)
                    cid = str(m.get("channel_id") or "channel")
                    role = "assistant" if (m.get("author_agent_id") or m.get("author_routine_id")) else "user"
                    conn.execute(
                        "INSERT OR REPLACE INTO messages(id, source, project, session_id, session_title, turn_index, timestamp, role, content) VALUES (?,?,?,?,?,?,?,?,?)",
                        (f"claude-cloud-msg:{mid}", "claude-code-cloud", f"channel:{cid}", cid, f"Cloud Channel {cid[:8]}", idx, str(m.get("created_at") or ""), role, text),
                    )
                    conv_msgs += 1
                    ing += 1
                _record_audit(audit_entries, container, rel_path, "ingested", len(items), ing, omit, "Claude Code Cloud channel messages")
                continue

            if lower == "channel_session_transcripts.json":
                ing = 0
                omit = 0
                for idx, t in enumerate(items):
                    if not isinstance(t, dict):
                        omit += 1
                        continue
                    text = sanitize_text(_extract_web_msg_text(t))
                    if not text:
                        omit += 1
                        continue
                    sid = str(t.get("session_id") or "cloud-session")
                    role = "user" if t.get("role") in ("human", "user") else "assistant"
                    conn.execute(
                        "INSERT OR REPLACE INTO messages(id, source, project, session_id, session_title, turn_index, timestamp, role, content) VALUES (?,?,?,?,?,?,?,?,?)",
                        (f"claude-cloud-tr:{sid}:{idx}", "claude-code-cloud", "claude-code-cloud", sid, f"Cloud Session {sid[:12]}", idx, str(t.get("created_at") or ""), role, text),
                    )
                    conv_msgs += 1
                    ing += 1
                _record_audit(audit_entries, container, rel_path, "ingested", len(items), ing, omit, "Claude Code Cloud session transcript turns")
                continue

            if lower == "project_files.json":
                fnames = [f"{x.get('folder') or ''}/{x.get('path')} ({x.get('size_bytes')}B)" for x in items if isinstance(x, dict)]
                _record_audit(audit_entries, container, rel_path, "omitted", len(items), 0, len(items), "metadata index only (Anthropic export omits raw file bytes for cloud project files)", fnames[:30])
                continue

            if lower == "routine_runs.json":
                _record_audit(audit_entries, container, rel_path, "omitted", len(items), 0, len(items), "execution status/timestamp logs only (no prompt or text content)")
                continue

            if lower == "agents.json":
                notes = [f"{a.get('name')} (instructions_len={len(a.get('instructions') or '')})" for a in items if isinstance(a, dict)]
                _record_audit(audit_entries, container, rel_path, "omitted", len(items), 0, len(items), "agent metadata only (empty instructions)", notes)
                continue

            _record_audit(audit_entries, container, rel_path, "omitted", len(items), 0, len(items), "channel metadata/membership table (no prose content)")
            continue

        # 8. Reflections & feedback
        if "feedback" in container_l or "reflection" in container_l or rel_l.startswith("reflections/"):
            refs = data.get("reflections", []) if isinstance(data, dict) else []
            ing = 0
            omit = 0
            for idx, r in enumerate(refs):
                if not isinstance(r, dict):
                    omit += 1
                    continue
                body = sanitize_text(str(r.get("content") or ""), limit=64000)
                if not body:
                    omit += 1
                    continue
                period = str(r.get("period") or idx)
                conn.execute(
                    "INSERT OR REPLACE INTO memories(id, source, project, name, updated_at, content) VALUES (?,?,?,?,?,?)",
                    (f"claude-web:reflection:{period}:{idx}", "claude-web-reflection", "claude.ai/reflections", f"reflection-{period}.md", str(r.get("updated_at") or r.get("created_at") or ""), body),
                )
                mem_count += 1
                ing += 1
            reason = "narrative reflection summaries" if ing else "usage/recap UUID telemetry only (no prose content)"
            _record_audit(audit_entries, container, rel_path, "ingested" if ing else "omitted", len(refs), ing, omit, reason)
            continue

        # 9. Connectors
        if "connector" in container_l or rel_l.startswith("connectors/"):
            conns = data.get("connectors", []) if isinstance(data, dict) else []
            notes = [f"{c.get('connector')} (active={c.get('removed_at') is None})" for c in conns if isinstance(c, dict)]
            conn.execute(
                "INSERT OR REPLACE INTO scheduled_tasks(id, source, name, schedule, enabled, target_path, details_json) VALUES (?,?,?,?,?,?,?)",
                ("claude-web:connectors", "claude-web-connectors", "Configured Claude.ai Connectors", "", 1, rel_path, sanitize_text(json.dumps(conns, ensure_ascii=False), limit=32000)),
            )
            sched_count += 1
            _record_audit(audit_entries, container, rel_path, "ingested", len(conns), len(conns), 0, "connector inventory recorded", notes)
            continue

        # 10. Artifacts (frames-000.zip) — metadata & links only
        if "frame" in container_l or rel_l.startswith("artifacts/"):
            arts = data.get("artifacts", []) if isinstance(data, dict) else []
            notes = [f"{a.get('title') or a.get('id')} ({a.get('type')}, visibility={a.get('visibility')})" for a in arts if isinstance(a, dict)]
            _record_audit(audit_entries, container, rel_path, "omitted", len(arts), 0, len(arts), "artifact metadata/links only (Anthropic export omits standalone artifact source code; chat code remains in conversations.json)", notes)
            continue

        _record_audit(audit_entries, container, rel_path, "omitted", 1, 0, 1, "unrecognized JSON schema")

    rebuild_fts(conn)
    conn.commit()
    conn.close()

    summary = {
        "db": str(Path(args.db).expanduser()),
        "messages_indexed": conv_msgs,
        "projects_indexed": proj_count,
        "memories_indexed": mem_count,
        "scheduled_tasks_indexed": sched_count,
        "audit_entries": audit_entries,
    }
    if args.audit_log:
        ap = Path(args.audit_log).expanduser()
        ap.parent.mkdir(parents=True, exist_ok=True)
        ap.write_text(json.dumps(summary, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(json.dumps({k: v for k, v in summary.items() if k != "audit_entries"}, indent=2))
    return 0


def cmd_stats(args: argparse.Namespace) -> int:
    db_path = Path(args.db).expanduser()
    conn = open_db(db_path, readonly=True)
    msg_by_src = {r["source"]: r["c"] for r in conn.execute("SELECT source, COUNT(*) AS c FROM messages GROUP BY source")}
    mem_by_src = {r["source"]: r["c"] for r in conn.execute("SELECT source, COUNT(*) AS c FROM memories GROUP BY source")}
    proj_cnt = conn.execute("SELECT COUNT(*) FROM projects").fetchone()[0]
    sched_cnt = conn.execute("SELECT COUNT(*) FROM scheduled_tasks").fetchone()[0]
    sess_cnt = conn.execute("SELECT COUNT(DISTINCT session_id) FROM messages").fetchone()[0]
    conn.close()
    print(
        json.dumps(
            {
                "db": str(db_path),
                "size_mb": round(db_path.stat().st_size / (1024 * 1024), 2),
                "sessions": sess_cnt,
                "messages_by_source": msg_by_src,
                "memories_by_source": mem_by_src,
                "projects": proj_cnt,
                "scheduled_tasks": sched_cnt,
            },
            indent=2,
        )
    )
    return 0


def cmd_search(args: argparse.Namespace) -> int:
    conn = open_db(Path(args.db).expanduser(), readonly=True)
    results: list[dict[str, Any]] = []
    limit = max(1, min(args.limit, 50))
    q = args.query

    if args.kind in ("all", "memories"):
        sql = """
            SELECT m.id, m.source, m.project, m.name, m.updated_at,
                   snippet(memories_fts, 4, '[', ']', ' ... ', 24) AS snip,
                   bm25(memories_fts) AS score
            FROM memories_fts
            JOIN memories m ON m.id = memories_fts.id
            WHERE memories_fts MATCH ?
        """
        params: list[Any] = [q]
        if args.source:
            sql += " AND m.source = ?"
            params.append(args.source)
        if args.project:
            sql += " AND m.project LIKE ?"
            params.append(f"%{args.project}%")
        sql += " ORDER BY score LIMIT ?"
        params.append(limit)
        for row in conn.execute(sql, params):
            results.append({"kind": "memory", **dict(row)})

    if args.kind in ("all", "projects"):
        sql = """
            SELECT p.id, p.source, p.name, p.description, p.updated_at,
                   snippet(projects_fts, 4, '[', ']', ' ... ', 24) AS snip,
                   bm25(projects_fts) AS score
            FROM projects_fts
            JOIN projects p ON p.id = projects_fts.id
            WHERE projects_fts MATCH ?
            ORDER BY score LIMIT ?
        """
        for row in conn.execute(sql, [q, limit]):
            results.append({"kind": "project", **dict(row)})

    if args.kind in ("all", "messages"):
        sql = """
            SELECT m.id, m.source, m.project, m.session_id, m.session_title, m.timestamp, m.role,
                   snippet(messages_fts, 4, '[', ']', ' ... ', 24) AS snip,
                   bm25(messages_fts) AS score
            FROM messages_fts
            JOIN messages m ON m.id = messages_fts.id
            WHERE messages_fts MATCH ?
        """
        params = [q]
        if args.source:
            sql += " AND m.source = ?"
            params.append(args.source)
        if args.project:
            sql += " AND m.project LIKE ?"
            params.append(f"%{args.project}%")
        sql += " ORDER BY score LIMIT ?"
        params.append(limit)
        for row in conn.execute(sql, params):
            results.append({"kind": "message", **dict(row)})

    conn.close()
    results.sort(key=lambda r: r.get("score", 0.0))
    print(json.dumps({"query": q, "count": len(results[:limit]), "results": results[:limit]}, indent=2, ensure_ascii=False))
    return 0


def cmd_list_memories(args: argparse.Namespace) -> int:
    conn = open_db(Path(args.db).expanduser(), readonly=True)
    sql = "SELECT id, source, project, name, updated_at, substr(content, 1, 180) AS preview FROM memories WHERE 1=1"
    params: list[Any] = []
    if args.project:
        sql += " AND project LIKE ?"
        params.append(f"%{args.project}%")
    sql += " ORDER BY project, name"
    rows = [dict(r) for r in conn.execute(sql, params)]
    conn.close()
    print(json.dumps({"count": len(rows), "memories": rows}, indent=2, ensure_ascii=False))
    return 0


def cmd_list_projects(args: argparse.Namespace) -> int:
    conn = open_db(Path(args.db).expanduser(), readonly=True)
    rows = [
        dict(r)
        for r in conn.execute(
            "SELECT id, source, name, description, length(prompt_template) AS prompt_chars, length(docs_text) AS docs_chars, updated_at FROM projects ORDER BY name"
        )
    ]
    conn.close()
    print(json.dumps({"count": len(rows), "projects": rows}, indent=2, ensure_ascii=False))
    return 0


def cmd_list_schedules(args: argparse.Namespace) -> int:
    conn = open_db(Path(args.db).expanduser(), readonly=True)
    rows = [dict(r) for r in conn.execute("SELECT id, source, name, schedule, enabled, target_path FROM scheduled_tasks ORDER BY source, name")]
    conn.close()
    print(json.dumps({"count": len(rows), "scheduled_tasks": rows}, indent=2, ensure_ascii=False))
    return 0


def cmd_show_session(args: argparse.Namespace) -> int:
    conn = open_db(Path(args.db).expanduser(), readonly=True)
    rows = [
        dict(r)
        for r in conn.execute(
            "SELECT turn_index, timestamp, role, content FROM messages WHERE session_id = ? ORDER BY turn_index LIMIT ?",
            (args.session_id, args.limit),
        )
    ]
    conn.close()
    print(json.dumps({"session_id": args.session_id, "turns": rows}, indent=2, ensure_ascii=False))
    return 0


def _slug(text: str) -> str:
    return re.sub(r"[^a-zA-Z0-9._-]+", "-", text).strip("-")[:80] or "item"


def cmd_export_markdown(args: argparse.Namespace) -> int:
    conn = open_db(Path(args.db).expanduser(), readonly=True)
    out = Path(args.out_dir).expanduser()
    (out / "projects").mkdir(parents=True, exist_ok=True)
    (out / "memories").mkdir(parents=True, exist_ok=True)
    (out / "schedules").mkdir(parents=True, exist_ok=True)

    p_count = 0
    for row in conn.execute("SELECT * FROM projects ORDER BY name"):
        md = f"# {row['name']}\n\n**Source:** {row['source']}  \n**Updated:** {row['updated_at']}\n\n"
        if row["description"]:
            md += f"## Description\n\n{row['description']}\n\n"
        if row["prompt_template"]:
            md += f"## Custom Instructions\n\n{row['prompt_template']}\n\n"
        if row["docs_text"]:
            md += f"## Knowledge Documents\n\n{row['docs_text']}\n"
        (out / "projects" / f"{_slug(row['name'])}.md").write_text(md, encoding="utf-8")
        p_count += 1

    m_count = 0
    for row in conn.execute("SELECT * FROM memories ORDER BY project, name"):
        subdir = out / "memories" / _slug(row["project"])
        subdir.mkdir(parents=True, exist_ok=True)
        (subdir / f"{_slug(row['name'])}.md").write_text(row["content"] + "\n", encoding="utf-8")
        m_count += 1

    s_count = 0
    for row in conn.execute("SELECT * FROM scheduled_tasks ORDER BY source, name"):
        details_obj: Any = None
        try:
            details_obj = json.loads(row["details_json"])
        except json.JSONDecodeError:
            pass
        md = (
            f"# {row['name']}\n\n"
            f"- **Source:** {row['source']}\n"
            f"- **Schedule:** `{row['schedule']}`\n"
            f"- **Enabled:** `{bool(row['enabled'])}`\n"
            f"- **Target path:** `{row['target_path']}`\n\n"
        )
        if isinstance(details_obj, dict) and details_obj.get("prompt"):
            md += f"## Prompt\n\n{details_obj['prompt']}\n\n"
        elif isinstance(details_obj, dict) and details_obj.get("prompt_withheld"):
            md += "## Prompt\n\n*(Withheld by Anthropic in export — copy manually from claude.ai/code/routines if needed.)*\n\n"
        md += f"## Raw Metadata\n\n```json\n{row['details_json']}\n```\n"
        (out / "schedules" / f"{_slug(row['source'] + '-' + row['name'])}.md").write_text(md, encoding="utf-8")
        s_count += 1

    conn.close()
    print(json.dumps({"output_dir": str(out), "projects": p_count, "memories": m_count, "schedules": s_count}, indent=2))
    return 0


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(description="Local Claude Code & Claude.ai SQLite FTS5 archive")
    parser.add_argument("--db", default=str(DEFAULT_DB), help="Path to SQLite archive DB")
    sub = parser.add_subparsers(dest="command", required=True)

    p_ic = sub.add_parser("index-code", help="Index ~/.claude projects, memories, plans, and Cowork schedules")
    p_ic.add_argument("--claude-home", default=str(DEFAULT_CLAUDE_HOME))
    p_ic.add_argument("--claude-desktop", default=str(DEFAULT_CLAUDE_DESKTOP))
    p_ic.add_argument("--skip-transcripts", action="store_true")
    p_ic.set_defaults(func=cmd_index_code)

    p_iw = sub.add_parser("index-web", help="Ingest one or more Claude.ai export ZIPs or extracted directories")
    p_iw.add_argument("export_paths", nargs="+")
    p_iw.add_argument("--audit-log", help="Optional JSON path to write detailed ingestion/omission audit log")
    p_iw.set_defaults(func=cmd_index_web)

    p_st = sub.add_parser("stats", help="Show archive statistics")
    p_st.set_defaults(func=cmd_stats)

    p_sr = sub.add_parser("search", help="Full-text search across memories, projects, and messages")
    p_sr.add_argument("query")
    p_sr.add_argument("--kind", choices=["all", "memories", "projects", "messages"], default="all")
    p_sr.add_argument("--source", help="Filter by source label (e.g. claude-code, claude-web, claude-code-cloud)")
    p_sr.add_argument("--project")
    p_sr.add_argument("--limit", type=int, default=12)
    p_sr.set_defaults(func=cmd_search)

    p_lm = sub.add_parser("list-memories", help="List indexed memories")
    p_lm.add_argument("--project")
    p_lm.set_defaults(func=cmd_list_memories)

    p_lp = sub.add_parser("list-projects", help="List indexed Claude.ai projects")
    p_lp.set_defaults(func=cmd_list_projects)

    p_ls = sub.add_parser("list-schedules", help="List indexed scheduled tasks")
    p_ls.set_defaults(func=cmd_list_schedules)

    p_ss = sub.add_parser("show-session", help="Show turns from a specific session ID")
    p_ss.add_argument("session_id")
    p_ss.add_argument("--limit", type=int, default=30)
    p_ss.set_defaults(func=cmd_show_session)

    p_em = sub.add_parser("export-markdown", help="Export projects, memories, and schedules as Markdown")
    p_em.add_argument("out_dir")
    p_em.set_defaults(func=cmd_export_markdown)

    return parser


def main(argv: list[str] | None = None) -> int:
    parser = build_parser()
    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    raise SystemExit(main())
