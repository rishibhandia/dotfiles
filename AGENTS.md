# Repository Agent Instructions (`chezmoi` Dotfiles)

This file is the entry point for **Codex**, **Antigravity (`agy`)**, and other
`AGENTS.md`-aware harnesses working in `~/.local/share/chezmoi`. The full
machine/infra runbook lives in [`CLAUDE.md`](CLAUDE.md), with architectural
walkthroughs in [`docs/dotfiles-walkthrough.md`](docs/dotfiles-walkthrough.md)
and [`docs/ai-parity-walkthrough.md`](docs/ai-parity-walkthrough.md).

## Core Commands

```bash
dots diff / dots apply            # Preview / deploy dotfiles to $HOME (human step)
dots test                         # Run setup verification tests (DOTFILES_CI=1 in CI)
dots ai status / diff / verify    # Inspect or verify AI parity state
dots ai sync --write              # Render canonical AI sources into chezmoi source only
```

## Multi-Harness AI Setup (Claude Code ↔ Codex ↔ Antigravity)

| Path | Role | Edit directly? |
|---|---|---|
| `ai-parity/shared/**` | Canonical cross-tool skills (`git-commit`, `keynote`, `llm-pdf-processing`, `matlab`, `matlab-runner`, `pdf-chunk`, `rex-servers`, `scientific-figures`, `smolvm-sandbox`, `socratic-tutor`, `zotero`) | **Yes** (then `dots ai sync --write`) |
| `ai-parity/adapters/**` | Codex/shared `SKILL.md` overrides, `agents/openai.yaml`, Codex-only skills (`pdf`, `verify`, `learned-patterns`) | **Yes** (then `dots ai sync --write`) |
| `ai-parity/contracts/**` | Shared `AGENTS.md`, Codex profiles, rules, and agents (`reviewer`, `debugger`, `git-commit`) | **Yes** (then `dots ai sync --write`) |
| `dot_codex/**`, `dot_agents/**`, migrated `dot_claude/skills/*` | Compiled parity outputs | **Never** (use `dots ai propose` for reverse intake) |
| `dot_gemini/config/**` | Antigravity (`agy`) global config: `symlink_skills.tmpl` → `~/.agents/skills`, `plugins/symlink_i-have-adhd.tmpl` → pinned submodule (NTFS junctions on Windows), `rules/AGENTS.md.tmpl` → `contracts/AGENTS.md`, personal `mcp_config.json.tmpl`, `hooks.json.tmpl` + Python `PreToolUse` hooks | **Yes** |
| `dot_gemini/antigravity-cli/**` | Fresh-machine `agy` CLI `create_settings.json.tmpl` seed (`create_` never overwrites existing machines) and `executable_statusline.{sh,ps1}` HUD scripts | **Yes** |
| `dot_claude/**` (non-migrated) | Legacy Claude-only config, agents, and `planned` skills | Only on explicit Claude request |

## Key Repository Rules

- **Strict `.personal` gating:** Personal-only MCPs (`tirith`, `superlogical`), skills (`zotero`, `keynote`), LiteParse, and 1Password calls must stay gated on `{{ if .personal }}` so work machines and non-personal CI templates never invoke them.
- **Protected & generated roots:** Treat non-migrated `dot_claude/**` as read-only unless the user explicitly requests a Claude change or accepts a proposal for a manifest-declared shared artifact. Never hand-edit or drop temp files/dirs under `dot_codex/`, `dot_agents/`, or migrated `dot_claude/skills/*` — parity verification fails closed on any unowned file or directory.
- **Chezmoi-safe skill filenames:** Avoid `run_`, `dot_`, `encrypted_`, `once_`, `onchange_`, `before_`, `after_` (or other attribute) prefixes, `.tmpl`/`.age`/`.asc`/`.literal` suffixes, and `.chezmoi*` names inside skill trees; use a `literal_` source name plus a manifest `chezmoi_mappings` entry when a deployed filename needs a reserved prefix.
- **Skill inventory & reverse intake:** Every top-level `dot_claude/skills/<name>` directory requires a `[[skills]]` entry in `ai-parity/manifest.toml` (`mode = "planned"` unless reviewed for Codex). Import rendered Claude/Codex edits with `dots ai propose` (run `dots add` first for `$HOME` edits).
- **Parity sync, recovery & verification:** Run `dots ai diff` before `dots ai sync --write`; never sync from a Git or chezmoi hook. Stage canonical edits, regenerated outputs, and `ai-parity/generated-state.json` together (`.githooks/pre-commit` enforces `dots ai verify --staged`). After an interrupted write, use `dots ai doctor` and explicit transaction finish/rollback — never remove a lock speculatively. Run `dots ai verify` and `PYTHONDONTWRITEBYTECODE=1 python3 -m unittest ai-parity/tests/test_ai_parity.py ai-parity/tests/test_chezmoi_deploy.py` before reporting parity work complete.
- **Runtime state stays unmanaged:** Never track or propose managing `~/.codex` runtime files (`config.toml`, `packages/`, `plugins/`, sqlite, sessions, `.tmp/`, auth), `~/.gemini` runtime files (`antigravity-cli/brain/`, `builtin/`, `antigravity/`, `antigravity-ide/`, OAuth/caches), or Rex's `$HOME`-local `rex skill setup` output (`~/.claude/skills/rex`, `~/.agents/skills/rex`).
- **Rex multiplexer (`dot_config/rex/init.lua`):** macOS-only (`.chezmoiignore`). `init.lua` only holds server-side keybindings, modes, custom actions, event hooks, and remote hosts (`rex.host`); themes/fonts live in Rex GUI Settings.
- **Windows compatibility:** `*.ps1.tmpl` must remain strictly ASCII (PowerShell 5.1 mis-decodes BOM-less UTF-8 em-dashes); JSON templates embedding Windows paths must backslash-escape (`replace "\\" "\\\\"`).
