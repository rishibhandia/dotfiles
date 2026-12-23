---
name: pages
description: "Create, inspect, read, edit, and export Apple Pages documents (.pages files) via Pages.app AppleScript on macOS. Use for building documents from Pages templates, reading body text and tables, replacing text across a document, or exporting .pages to PDF, Microsoft Word (.docx), EPUB, RTF, or plain text. macOS only; requires Pages.app."
---

# Apple Pages Documents (`.pages`)

Create, inspect, edit, and export `.pages` documents through the installed `Pages.app` AppleScript interface. Works alongside the `keynote` and `numbers` skills for the full Apple iWork suite.

Requirements: macOS, `Pages.app`, Python 3.9+, and `osascript`.

## Resolve the bundled bridge

Set `PAGES_SKILL_DIR` to the directory containing this `SKILL.md` (do not assume a tool-specific home directory):

```bash
PAGES_SKILL_DIR="/absolute/path/to/pages"
BRIDGE="$PAGES_SKILL_DIR/scripts/pages_bridge.py"
```

## Core workflow

1. Preserve the source document — work on a copy unless the user explicitly requests in-place edits.
2. List installed templates instead of guessing names.
3. Use `pages_bridge.py` for deterministic operations (it passes all text and paths via AppleScript `argv`, so quotes, Unicode, LaTeX, and newlines are safe).
4. Export to PDF (or render pages) and visually verify layout before delivering final output.

## Commands

### List installed templates

```bash
python3 "$BRIDGE" list-templates
```

### Inspect document structure

```bash
python3 "$BRIDGE" inspect document.pages
```

Returns JSON with template name, document-body flag, page/section/table/image/text-item counts, word/character counts, and a body-text preview.

### Read body text and tables

```bash
python3 "$BRIDGE" read document.pages
python3 "$BRIDGE" read document.pages --json
```

### Create a new `.pages` document

```bash
python3 "$BRIDGE" create output.pages --template "Blank" --body "Draft opening paragraph."
python3 "$BRIDGE" create output.pages --template "Blank" --body-file notes.txt
```

### Update body text or replace strings (copy-safe)

```bash
python3 "$BRIDGE" set-body input.pages output.pages --body-file updated.txt
python3 "$BRIDGE" append input.pages output.pages --text $'\nAdditional paragraph.'
python3 "$BRIDGE" replace input.pages replacements.json output.pages
```

`replacements.json` maps exact strings to replacement strings (`{"OLD": "NEW"}`). Writes to `output.pages` by default; pass `--force` to overwrite an existing file.

### Export `.pages` to PDF, Word, EPUB, RTF, or text

```bash
python3 "$BRIDGE" export document.pages output.pdf --format pdf --quality best
python3 "$BRIDGE" export document.pages output.docx --format docx
python3 "$BRIDGE" export document.pages output.epub --format epub
python3 "$BRIDGE" export document.pages output.rtf --format rtf
python3 "$BRIDGE" export document.pages output.txt --format txt
```

Supported formats: `pdf`, `docx`, `epub`, `rtf`, `txt`, `pages09`.

## Limitations

- macOS only (`Pages.app` will launch if not already running).
- Page-layout templates (`document body` = `false`) store content in floating `text items` rather than `body text`; `inspect` reports both counts so you know which model the document uses.
- Complex rich-text styling inside a single paragraph (mixed bold/italic runs) is preserved best when converting via `.docx` or styling in Pages directly.
