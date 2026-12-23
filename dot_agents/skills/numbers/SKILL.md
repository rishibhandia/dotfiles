---
name: numbers
description: "Create, inspect, read, edit, and export Apple Numbers spreadsheets (.numbers files) via Numbers.app AppleScript on macOS. Use for inspecting sheets and tables, reading cell values or formulas, creating spreadsheets from JSON/CSV specs, setting cells/formulas, or exporting .numbers to Excel (.xlsx), CSV, or PDF. macOS only; requires Numbers.app."
---

# Apple Numbers Spreadsheets (`.numbers`)

Create, inspect, edit, and export `.numbers` workbooks through the installed `Numbers.app` AppleScript interface. Works alongside the `keynote` and `pages` skills for the full Apple iWork suite.

Requirements: macOS, `Numbers.app`, Python 3.9+, and `osascript`.

## Resolve the bundled bridge

Set `NUMBERS_SKILL_DIR` to the directory containing this `SKILL.md` (do not assume a tool-specific home directory):

```bash
NUMBERS_SKILL_DIR="/absolute/path/to/numbers"
BRIDGE="$NUMBERS_SKILL_DIR/scripts/numbers_bridge.py"
```

## Core workflow

1. Preserve the source workbook — write edits to a copy unless the user explicitly asks for in-place changes.
2. Remember Numbers' object hierarchy: `document` → `sheets` → `tables` → `rows`/`columns`/`cells`. Unlike Excel, a single Numbers sheet can hold multiple named tables.
3. Use `inspect` first to discover exact sheet and table names before reading or updating cells.
4. Use live Numbers formulas (`=SUM(B2:B10)`, `=AVERAGE(...)`) rather than hardcoded totals, and never alter measured data cells unless explicitly requested.

## Commands

### List installed templates

```bash
python3 "$BRIDGE" list-templates
```

### Inspect sheets and tables

```bash
python3 "$BRIDGE" inspect budget.numbers
```

Returns JSON listing every sheet, its tables, row/column counts, header/footer row counts, and header previews.

### Read a table

```bash
python3 "$BRIDGE" read budget.numbers --sheet "Sheet 1" --table "Table 1" --format markdown
python3 "$BRIDGE" read budget.numbers --sheet "Sheet 1" --table "Table 1" --formulas --format json
```

### Create a new `.numbers` workbook from a JSON spec

```bash
python3 "$BRIDGE" create spec.json output.numbers
```

Example `spec.json` (strings beginning with `=` become live Numbers formulas):

```json
{
  "template": "Blank",
  "sheets": [
    {
      "name": "Summary",
      "table": "Results",
      "headers": ["Sample", "Peak (THz)", "FWHM (GHz)"],
      "rows": [
        ["S1", 1.42, 85],
        ["S2", 1.38, 92],
        ["Mean", "=AVERAGE(B2:B3)", "=AVERAGE(C2:C3)"]
      ]
    }
  ]
}
```

### Set specific cells or formulas (copy-safe)

```bash
python3 "$BRIDGE" set-cells input.numbers updates.json output.numbers --sheet "Summary" --table "Results"
```

`updates.json` is an object mapping cell coordinates (`"B4": "=SUM(B2:B3)"`, `"A4": "Total"`) to values or formulas.

### Convert CSV / Excel into `.numbers`

```bash
python3 "$BRIDGE" import-file data.csv output.numbers
python3 "$BRIDGE" import-file model.xlsx output.numbers
```

### Export `.numbers` to Excel, CSV, or PDF

```bash
python3 "$BRIDGE" export budget.numbers output.xlsx --format xlsx
python3 "$BRIDGE" export budget.numbers output.pdf --format pdf --quality best
python3 "$BRIDGE" export budget.numbers out_csv_dir --format csv
```

Note: Numbers' CSV export writes a directory containing one `.csv` per table when a workbook has multiple tables.

## Limitations

- macOS only (`Numbers.app` launches if not running).
- Very large tables (> 1,000 rows) are slower via per-cell AppleScript; for bulk datasets, generate a `.csv` or `.xlsx` first and use `import-file` into Numbers.
