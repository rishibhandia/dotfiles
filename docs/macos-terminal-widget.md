# Terminal Widget recipes (macOS)

Moved out of the repo `CLAUDE.md` to keep per-session context small. The shim itself (`~/.local/bin/terminal-widget`) and its completions are described there.

**Widget recipes.** Terminal Widget's intended model (see
[terminalwidget.app/cli](https://terminalwidget.app/cli/) and `/recipes`): place a widget,
name its **Target name** in Edit Widget, then write to that target from anything — CLI,
Shortcuts, AppleScript, or the URL scheme. The house style is *one small script per
widget*, stored in `~/bin` upstream (here: `dot_local/bin/`, already on `PATH`), scheduled
by a launchd user agent. Content is normally **piped in** (`--text -`, `--chart -`,
`--table -`, `--json -`), which keeps your shell's PATH and aliases and sidesteps the
CLI's sandbox.

| Script | Widget | Schedule |
|--------|--------|----------|
| `dot_local/bin/executable_tw-memory` | target `widget1` — memory sections (App/Wired/Compressed/Cached/Free) as labelled coloured bars | `com.rishi.tw-memory` LaunchAgent, 60s |
| `dot_local/bin/executable_tw-energy` | target `energy` — top energy consumers as coloured bars | `com.rishi.tw-energy` LaunchAgent, 120s |

**One target per widget.** Two scripts pointed at the same target just overwrite each
other every interval. Adding a recipe means placing a new widget and setting its
**Target name** to match — a GUI step in Edit Widget that cannot be scripted.

Both are gated darwin + personal. Conventions worth keeping for future `tw-*` recipes:
- Always pass `--background-mode` on anything scheduled; otherwise each firing hands off
  through LaunchServices and steals focus.
- The CLI is sandboxed and **cannot read arbitrary file paths** — `--json foo.json` and
  `--table foo.csv` fail outside its scopes. Pipe instead.
- Charts autoscale to the data range; pass `--base-zero` for percentages so a 2% drift
  doesn't render as a cliff.
- The small widget family is ~155pt square and fits about a title, a chart, and one
  caption. Stacking a second caption, timestamp, and buttons makes them overlap.
- Memory usage = `(active + wired + compressed) / hw.memsize` from `vm_stat`, matching
  Activity Monitor. `memory_pressure`'s "free percentage" measures pressure, not usage,
  and reads far too optimistic.
- `--append`/`--limit` can maintain a rolling series in-app, but cannot carry
  `--caption-*`; the upstream network-speed recipe keeps a history file and passes the
  full series with `--chart`, which is what `tw-memory` does.
- zsh does not word-split unquoted variables: stash flags in an array
  (`args=(--theme dark)` … `"${args[@]}"`), never a plain string.
- `--title` is rejected alongside `--table`; let the header row label the table.
- **Colour comes from ANSI, not from tables.** Tables take colour only from widget-level
  flags (`--text-color` etc.) — there is no per-cell or per-row colour. For anything
  where colour must carry meaning (severity, category), emit truecolor escapes
  (`\033[38;2;R;G;Bm`) into `--text -` with `--ansi-mode on`; they survive into the
  payload and render. Both `tw-*` scripts draw their bars from `█`/`░` this way.
- `awk`'s `%-9s` pads by **bytes**, so a multi-byte character (`…`) silently overruns the
  field and breaks column alignment. Truncate to ASCII in fixed-width output.
- Use `--font Menlo` whenever output is column-aligned; the default proportional font
  makes block-character bars ragged.
- Grouped series (`--chart "a b/c d"` with comma-separated `--fg`) render **side by
  side, not stacked**, and there is no legend — at small widget sizes, labelled ANSI rows
  communicate a breakdown better than an unlabelled multi-series chart.
- **Time-series stacked charts were tried and abandoned — don't redo this.** A 100%
  stacked column chart (Muller plot) of the memory mix over time looked bad at widget
  size in every form attempted, and the labelled section bars read better. What was
  learned, so it needn't be rediscovered:
  - There is **no stacked chart format**; grouped series render side by side, and there
    is no legend.
  - Drawn from `█` cells, resolution is one row per `1/HEIGHT` of RAM — at `HEIGHT=8`
    that is 12.5%, so anything under ~6% (usually Free) vanishes entirely.
  - **ANSI background colours do render** (verified on-screen), so a cell can carry two
    colours, and the lower block glyphs `U+2581..U+2588` fill 1/8..8/8. That buys
    `HEIGHT * 8` levels — 64 levels, 1.6% of RAM — and it still looked bad.
  - **A real PNG cannot be scheduled.** `--image` reads only from the app's own group
    container (not `/tmp`, `~/.local/state`, `/Users/Shared`, `~/Public`,
    `~/Library/Caches`, or `~/Library/Application Support` — all verified), and a
    launchd-spawned process cannot write there without Full Disk Access, failing with
    `PermissionError: [Errno 1] Operation not permitted` even when overwriting an
    existing file. An interactive shell succeeds because the terminal already holds
    that grant. `data:` URIs are rejected outright. Text has no such restriction.
- Energy impact comes from `top`'s POWER column — the same unitless score Activity
  Monitor's Energy tab shows (CPU, GPU, wakeups, I/O), **not watts**. Treat it as a
  ranking. It needs `top -l 2` (the first sample has no delta), which costs ~2s per run
  and is why `tw-energy` runs at 120s rather than 60s. Filter out `top` itself, which
  otherwise ranks near the top of its own measurement.
- Both stats scripts map PIDs to full command paths and group by the outermost `.app`,
  so a browser's content processes report as one row instead of a dozen.
