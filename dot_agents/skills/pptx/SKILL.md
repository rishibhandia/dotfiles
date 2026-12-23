---
name: pptx
description: "Create, inspect, extract, edit, audit, and preview Microsoft PowerPoint (.pptx) decks safely using local tools. Use when generating or updating .pptx presentations, inspecting slide geometry and speaker notes, replacing text across slides, checking layout overlaps/bounds, or rendering slide previews."
---

# PowerPoint Toolkit (`.pptx`)

Create, inspect, audit, and edit `.pptx` presentations locally with bounded, atomic operations. Always preserve source decks by writing to a copy unless the user explicitly asks for in-place changes.

## Resolve the bundled helper

Set `PPTX_SKILL_DIR` to the directory containing this `SKILL.md` (do not assume a tool-specific home directory). Run with `uv run` so `python-pptx` resolves cleanly on demand.

```bash
PPTX_SKILL_DIR="/absolute/path/to/pptx"
PPTX_TOOL="$PPTX_SKILL_DIR/scripts/pptx_tool.py"
```

## Core commands

### Inspect slides, geometry, and speaker notes

```bash
uv run "$PPTX_TOOL" inspect deck.pptx
```

Outputs JSON with slide dimensions (inches), layout names, shape bounds (`left`, `top`, `width`, `height`), font sizes, tables, image counts, and speaker notes.

### Extract concise slide text and notes

```bash
uv run "$PPTX_TOOL" extract deck.pptx
```

### Audit layout geometry and typography

```bash
uv run "$PPTX_TOOL" audit deck.pptx
```

Flags shapes extending past slide bounds, overlapping sibling text/image boxes, very small text (`< 10 pt`), and empty text placeholders. Review findings visually — some overlaps are intentional design elements.

### Create a new `.pptx` from a JSON spec

```bash
uv run "$PPTX_TOOL" create spec.json output.pptx
```

Default canvas is widescreen 16:9 (`13.333 × 7.5 in`). Each slide supports `layout` (`title`, `bullets`, `two_column`, `table`, `image`), `title`, `subtitle`, `bullets`, `left`/`right`, `table` (`headers`/`rows`), `image` (`path`, optional `caption`), and `notes`.

Example `spec.json`:

```json
{
  "theme": {"bg": "#FFFFFF", "primary": "#1B365D", "accent": "#C84B31", "text": "#222222"},
  "slides": [
    {"layout": "title", "title": "Ultrafast THz Spectroscopy", "subtitle": "Group Update"},
    {
      "layout": "bullets",
      "title": "Main Findings",
      "bullets": ["Signal-to-noise improved 2.4x", "Delay drift eliminated via active feedback"],
      "notes": "Highlight the calibration step before showing the 2D map."
    }
  ]
}
```

### Targeted text replacement (copy-safe)

```bash
uv run "$PPTX_TOOL" replace input.pptx replacements.json output.pptx
```

Replaces strings across slide text frames, tables, and speaker notes into a new file (`--force` to overwrite).

### Visual preview (recommended after any visual change)

Convert to PDF with LibreOffice (`soffice`) and render PNGs when `pdftoppm` is installed:

```bash
soffice --headless --convert-to pdf --outdir /tmp/pptx-preview output.pptx
pdftoppm -png -r 150 /tmp/pptx-preview/output.pdf /tmp/pptx-preview/slide
```

Inspect rendered slide PNGs with `read_file` to verify alignment, readability, and figure aspect ratios.
