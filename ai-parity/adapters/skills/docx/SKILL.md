---
name: docx
description: "Create, inspect, extract, edit, and convert Microsoft Word (.docx) documents safely using local tools. Use when generating reports or memos as .docx, inspecting structure/tables/comments, performing targeted text replacements, or converting between .docx, Markdown, and PDF."
---

# Word Document Toolkit (`.docx`)

Work locally on `.docx` files with bounded, atomic operations. Preserve source documents by writing edits to a new output path unless the user explicitly asks for an in-place update.

## Resolve the bundled helper

Set `DOCX_SKILL_DIR` to the directory containing this `SKILL.md` (do not assume a tool-specific home directory). Run the helper with `uv run` so its pinned `python-docx` dependency resolves automatically without touching system Python.

```bash
DOCX_SKILL_DIR="/absolute/path/to/docx"
DOCX_TOOL="$DOCX_SKILL_DIR/scripts/docx_tool.py"
```

## Core commands

### Inspect structure, tables, and review metadata

```bash
uv run "$DOCX_TOOL" inspect document.docx
```

Returns JSON with paragraph/table/section counts, heading outline, style usage, core properties, and whether the package contains XML comments or tracked-change markup (`w:ins` / `w:del`).

### Extract structured text and tables

```bash
uv run "$DOCX_TOOL" extract document.docx --max-paragraphs 200
```

For quick reading inside Antigravity, prefer native document reading (`read_file`); use `extract` when you need machine-readable Markdown/text or scripted post-processing.

### Create a new `.docx` from JSON spec or Markdown

From a structured JSON spec (supports `title`, `subtitle`, `author`, and `blocks` of type `heading`, `paragraph`, `bullets`, `numbered`, `table`, `page_break`, `image`):

```bash
uv run "$DOCX_TOOL" create spec.json output.docx
```

Example `spec.json`:

```json
{
  "title": "Quarterly Summary",
  "subtitle": "FY2026 Q4",
  "blocks": [
    {"type": "heading", "level": 1, "text": "Key Results"},
    {"type": "paragraph", "text": "Measured throughput increased by 18%."},
    {"type": "bullets", "items": ["Lower latency", "Zero regressions"]},
    {"type": "table", "headers": ["Metric", "Before", "After"], "rows": [["P95", "42 ms", "31 ms"]]}
  ]
}
```

From Markdown via `pandoc` (when installed):

```bash
pandoc input.md -o output.docx
```

### Targeted text replacement (copy-safe)

```bash
uv run "$DOCX_TOOL" replace input.docx replacements.json output.docx
```

`replacements.json` is a JSON object mapping exact strings to replacements (`{"OLD": "NEW"}`). Replaces across body paragraphs, headers, footers, and table cells while preserving paragraph styles; writes atomically to `output.docx` (pass `--force` to overwrite an existing file).

### Convert & visually verify

Export `.docx` to PDF using LibreOffice when installed, then visually inspect rendered pages:

```bash
soffice --headless --convert-to pdf --outdir /tmp/docx-preview output.docx
```

If `pdftoppm` is available:

```bash
pdftoppm -png -r 150 /tmp/docx-preview/output.pdf /tmp/docx-preview/page
```

Always confirm that generated `.docx` files parse cleanly with `inspect` and render properly before reporting completion.

## Limitations

- For complex OOXML tracked-changes authoring (`w:ins` / `w:del` revision authorship) or deep custom XML manipulation, inspect the unpacked ZIP XML directly on a copy and validate every modified XML part with `xml.etree.ElementTree` before repacking.
- Does not decrypt password-protected documents or silently install system tools (`pandoc`, `soffice`, `pdftoppm`).
