---
name: claude-history
description: "Search and export a local archive of past Claude Code conversations, project memories, plans, Cowork scheduled tasks, and Claude.ai data exports (conversations, projects, memories). Use when the user asks to recall past work from Claude ('how did we solve X in Claude?', 'find that Claude chat/project/memory', 'what were my Claude scheduled tasks?') or wants to index/update a newly downloaded Claude.ai export ZIP."
---

# Claude History & Context Archive

Query a local, read-only SQLite FTS5 archive (`~/.local/share/claude-archive/history.sqlite`) built from Claude Code (`~/.claude/`) and optional Claude.ai export ZIPs (`Settings → Privacy → Export Data`). The archive lives outside chezmoi so personal transcripts never enter dotfiles or consume always-on context.

## Resolve the bundled tool

Set `CLAUDE_HISTORY_DIR` to the directory containing this `SKILL.md` (do not assume a tool-specific home directory). The script uses Python 3.10+ stdlib only (`sqlite3`, `json`, `zipfile`).

```bash
CLAUDE_HISTORY_DIR="/absolute/path/to/claude-history"
ARCHIVE="$CLAUDE_HISTORY_DIR/scripts/claude_archive.py"
```

## Searching past Claude context (read-only)

### Full-text search across memories, projects, and chat turns

```bash
python3 "$ARCHIVE" search "auth middleware" --limit 10
python3 "$ARCHIVE" search "backup script" --kind memories
python3 "$ARCHIVE" search "deployment pipeline" --source claude-code --project my-repo
python3 "$ARCHIVE" search "custom instructions" --kind projects
```

### List indexed memories, Claude.ai projects, or scheduled tasks

```bash
python3 "$ARCHIVE" stats
python3 "$ARCHIVE" list-memories --project my-repo
python3 "$ARCHIVE" list-projects
python3 "$ARCHIVE" list-schedules
```

### Read a specific conversation session (bounded)

```bash
python3 "$ARCHIVE" show-session "<session_id>" --limit 25
```

## Updating / ingesting exports

### Index local Claude Code state (`~/.claude/projects/*/memory/*.md`, `*.jsonl`, `plans/`, Cowork schedules)

```bash
python3 "$ARCHIVE" index-code
```

### Ingest a Claude.ai official data export ZIP (`Settings → Privacy → Export Data`)

```bash
python3 "$ARCHIVE" index-web ~/Downloads/data-*.zip
```

Automatically imports `conversations.json`, `projects.json` (project prompts + text knowledge docs), `memories.json`, and any scheduled-task payloads inside the archive.

### Export projects, memories, and schedules to readable Markdown

```bash
python3 "$ARCHIVE" export-markdown ~/Desktop/claude-export-review
```

## Privacy & safety rules

- The indexer automatically strips base64 image blobs, bulky tool-result dumps, and common secret token patterns (`sk-`, `ghp_`, `xox*`, private key blocks) before storing text.
- Never print raw credentials or private keys if any ever appear in archived excerpts; report exposure immediately.
- Never commit `~/.local/share/claude-archive/history.sqlite` to Git or chezmoi.
