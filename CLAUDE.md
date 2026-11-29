# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Repository Overview

This is a **chezmoi** dotfiles repository for cross-platform configuration management (macOS, Linux, Windows). Chezmoi manages dotfiles by storing source files in this repository and applying them to the home directory.

## Bootstrap a New Machine

**macOS / Linux:**
```bash
sh -c "$(curl -fsSL https://raw.githubusercontent.com/rishibhandia/dotfiles/main/install.sh)"
```

**Windows (PowerShell):**
```powershell
iwr -useb https://raw.githubusercontent.com/rishibhandia/dotfiles/main/install.ps1 | iex
```

The install script will:
1. Install Xcode CLI tools (macOS) or build dependencies (Linux)
2. Install Homebrew
3. Install chezmoi
4. Apply dotfiles
5. Set zsh as default shell

On **Windows**, `install.ps1` asks personal vs. work **first**, before any package
manager runs (`DOTFILES_WORK=1` / `DOTFILES_PERSONAL=1` answer it unattended), and
exports the answer so `chezmoi init` doesn't ask again. **Work machines never touch
Scoop**: git/chezmoi come from `winget --scope user` or portable binaries, and the
template forces `portable = true`. Personal machines install Scoop + the full
Scoopfile; if that fails they fall back to portable with a warning. See README
"Re-run from scratch" for why a plain re-run reuses cached answers.

## Common Commands

Use the `dots` command (defined in `scripts.zsh` / `dots.ps1`):

```bash
dots apply      # Apply dotfiles to home directory
dots apply -v   # Apply with verbose output
dots diff       # Preview changes before applying
dots status     # Show status of managed files
dots update     # Pull latest changes and apply
dots edit FILE  # Edit a dotfile source
dots add FILE   # Add a new file to chezmoi
dots cd         # Go to dotfiles source directory
dots git ...    # Run git commands in dotfiles repo
dots test       # Run setup verification tests
dots doctor     # Check chezmoi health
```

Or use raw chezmoi commands:
```bash
chezmoi apply
chezmoi diff
chezmoi init    # Re-run templates after config changes
```

## Architecture

### Chezmoi File Naming Conventions
- `dot_` prefix → dotfile (e.g., `dot_zshrc` → `~/.zshrc`)
- `_config/` → `~/.config/`
- `.tmpl` suffix → Go template processed with chezmoi data
- Files in `.chezmoitemplates/` are reusable template snippets
- `symlink_` prefix → the target is a **symlink**, and the source file's *contents* are the link target path (e.g. `dot_local/bin/symlink_terminal-widget` → `~/.local/bin/terminal-widget` pointing at the path inside the file)
- **`include` paths use the actual source filename**, not the target name. For example, `.chezmoiexternal.toml.tmpl` is included as `{{ include ".chezmoiexternal.toml.tmpl" }}`, not `dot_chezmoiexternal.toml.tmpl`. The `dot_` prefix is only for files that chezmoi renames when applying to the home directory; chezmoi-native config files (`.chezmoi*.toml.tmpl`, `.chezmoiignore`, etc.) already start with a dot and don't use `dot_`.

### Template System
The main configuration template `.chezmoi.toml.tmpl` defines:
- **Machine detection**: Identifies specific machines by a stable signal — MacBook Pro 14" M5 Max (`Mac17,7`) → `rishi-mbp-2025` via hardware model; MacBook Pro 2019 and Mac Mini 2020 via ComputerName; Ubuntu via hostname
- **Feature flags**: `ephemeral`, `work`, `headless`, `personal` for conditional configuration
- **1Password integration**: long-lived secrets use guarded chezmoi templates;
  LLM API keys use command-scoped `op run` injection from reference-only config

### Key Configuration Files
| Source Path | Target | Purpose |
|-------------|--------|---------|
| `private_dot_zshenv.tmpl` | `~/.zshenv` | Non-secret environment variables and XDG paths |
| `dot_config/llm/private_secrets.env.op` | `~/.config/llm/secrets.env.op` | Personal-only 1Password references for LLM API keys |
| `dot_config/zsh/dot_zshrc` | `~/.config/zsh/.zshrc` | Main shell config, history, completions |
| `dot_config/zsh/scripts.zsh.tmpl` | `~/.config/zsh/scripts.zsh` | Custom shell functions |
| `dot_config/zsh/aliases/aliases` | `~/.config/zsh/aliases/aliases` | Shell aliases |
| `dot_config/git/config.tmpl` | `~/.config/git/config` | Git user config (templated email) |
| `dot_config/nvim/init.vim` | `~/.config/nvim/init.vim` | Neovim configuration |
| `dot_config/tmux/tmux.conf.tmpl` | `~/.config/tmux/tmux.conf` | Tmux configuration (macOS/Linux) |
| `dot_config/psmux/psmux.conf.tmpl` | `~/.config/psmux/psmux.conf` | psmux configuration (Windows) |
| `dot_config/rex/init.lua` | `~/.config/rex/init.lua` | Rex multiplexer config (macOS only; keybindings, actions, events, remote hosts) |
| `dot_gemini/config/*` | `~/.gemini/config/*` | Antigravity (`agy`) global config (skills bridge, shared `AGENTS.md`, MCPs, plugins, hooks) |

### XDG Directory Structure
This repo follows XDG Base Directory spec:
- `XDG_CONFIG_HOME` = `~/.config`
- `ZDOTDIR` = `~/.config/zsh` (zsh files in config, not home)

### Notable Shell Functions (in `scripts.zsh.tmpl`)
- `dots()` - Dotfiles management command (see Common Commands above)
- `extract()` / `x` - Universal archive extractor (20+ formats)
- `gcm()` - AI-powered git commit message generator using LLM
- `q()` / `qv()` - Ask questions about web pages or YouTube videos via LLM
- `sheet2csv()` - Extract spreadsheet data from images using Gemini AI
- `pdf2text()` - Extract text from PDFs using Gemini AI
- `bbstatus()` - Backblaze Personal Backup status (activity, remaining files/GB, last completed). Reads the app's state files under `/Library/Backblaze.bzpkg/bzdata` since the product ships no CLI. Gated to **darwin + personal** (zsh-only; Windows uses PowerShell + a different path)

### Neovim Configuration (`dot_config/nvim/init.vim`)
- **Plugin manager**: vim-plug — auto-installs on first launch if missing
- **Plugins**: catppuccin theme, telescope.nvim (fuzzy finder), cheatsheet.nvim
- **Key bindings**:
  - `<leader>?` — open cheatsheet browser (via cheatsheet.nvim + telescope)
  - `<leader>ff` — fuzzy file finder (telescope)
  - `<leader>fg` — live grep (telescope)
- **New machine setup**: `run_once_after_01` scripts run `nvim --headless +PlugInstall` on both macOS/Linux and Windows
- **Windows target**: Windows nvim reads `$LOCALAPPDATA/nvim`, not `~/.config/nvim`, so `AppData/Local/nvim/init.vim.tmpl` emits the same config there (via `include` of the Unix source, which stays the single source of truth). Paths inside init.vim use `stdpath('config')` so one file works on every OS. `.chezmoiignore` skips `AppData` on Unix and `.config/nvim` on Windows.
- Add custom cheatsheets at `~/.config/nvim/cheatsheet.txt` (format: `## Section` + `command | description`)

### Terminal Multiplexer (tmux / psmux)
- **tmux** (macOS/Linux) and **psmux** (Windows) share configuration via `.chezmoitemplates/tmux-shared`
- Shared settings (mouse, vi keys, status bar, keybindings) live in the template; platform-specific settings live in each config file
- Edit `.chezmoitemplates/tmux-shared` to change settings for both platforms at once
- tmux config adds Unix-specific terminal settings (`default-terminal`, `terminal-overrides`, `allow-passthrough`)
- psmux auto-launches on PowerShell terminal open (attaches to `main` session or creates one); skipped inside existing sessions, VS Code, and non-interactive contexts
- **psmux installation**: Via Scoop when available, otherwise portable binary from GitHub releases to `~/.local/bin/psmux/` (installed by `run_once_after_01-install-cli-tools.ps1.tmpl`)
- **psmux default shell**: Scoop pwsh shim on Scoop machines; on portable machines, in order: the system MSI install at the fixed path `$env:ProgramFiles\PowerShell\7\pwsh.exe` (IT/Microsoft-Update managed — preferred so psmux gets the copy that stays current), then the PowerShell 7 zip at the fixed path `~/.local/opt/pwsh/pwsh.exe`, then Windows PowerShell 5.1 if both are missing. The template only builds the MSI path when `ProgramFiles` is set, so non-Windows CI renders can't `stat` a bogus relative path. The zip is installed by a `run_once_before_` script precisely so `psmux.conf`'s `stat` check sees it on the first apply — chezmoi renders target templates *after* before-scripts run

### Rex Terminal Multiplexer (`dot_config/rex/init.lua`)
- Managed at `dot_config/rex/init.lua` → `~/.config/rex/init.lua` (macOS-only via `.chezmoiignore`).
- **Scope split (by Rex's design):** `init.lua` is read by Rex Server and configures keybindings (`rex.bind`), modes (`rex.mode`), custom actions (`rex.action`), event handlers (`rex.on`), and remote servers (`rex.host`). Visual/app preferences (theme, font, padding, Tailscale Serve, Remote Control) live in `~/Library/Preferences/com.superlogical.rex.plist` via GUI **Settings (`Cmd+,`)** and have no Lua API.
- **Matching Ghostty appearance:** import `/Applications/Ghostty.app/Contents/Resources/ghostty/themes/Catppuccin Macchiato` under **Settings → Themes → Import Theme**, and set **Hack Nerd Font Mono**, size **12** under **Settings → Terminal → Typography**.
- **Built-in agent skill (`rex skill setup`):** installs `~/.claude/skills/rex` and `~/.agents/skills/rex` (the latter automatically visible to both Codex and Antigravity via the `~/.gemini/config/skills` symlink/junction) plus session-start hooks. Keep it `$HOME`-local — do **not** `dots add` it into chezmoi, so Rex updates it dynamically and `ai-parity` stays closed.
- Validate changes with `rex config check` and apply with `rex config reload`.
- **Remote hosts / servers:** declared with `rex.host{ label, endpoints }` in `init.lua` (currently `mini`). Always use the Rex node's MagicDNS **hostname** (`https://<node>-rex.<tailnet>.ts.net`), never the 100.x IP — the IP fails TLS and falls back to `:7297`, giving "Nothing is listening". `run_onchange_after_reload-rex-config.sh.tmpl` (darwin) runs `rex config reload` whenever `init.lua` changes, because reload is local-socket-only and can't be pushed remotely.
- **Full notes** (server/host/home model, setting up a new server, gotchas, ssage-in-Rex): the parity-shared **`rex-servers`** skill — canonical source `ai-parity/shared/skills/rex-servers/SKILL.md`, rendered to Claude (`~/.claude/skills`) and Codex/agy (`~/.agents/skills`). Edit the canonical file, then `dots ai sync --write`. macOS-only via `.chezmoiignore`.

### Navi Cheatsheets
Cheats live in `dot_local/share/navi/cheats/` and sync to `~/.local/share/navi/cheats` on every OS. navi's *built-in* default cheat path varies by platform (`directories` crate: `%APPDATA%`-based on Windows, Application Support on some macOS builds), so both shells export `NAVI_PATH` pointing at the managed dir — navi's highest-precedence setting. The zsh widget loads in `.zshrc`, the PowerShell widget in `profile.ps1` (both guarded on navi existing; navi is not installed in Windows portable mode).

### macOS App CLI Shims
Some macOS apps ship a CLI inside their `.app` bundle. Expose those as a symlink in
`~/.local/bin` (already on `PATH` via `private_dot_zshenv.tmpl`) rather than a shell
function — a symlink works in scripts, cron, launchd, and non-zsh shells, while a
function only exists in interactive zsh.

| Shim | Target | Gating |
|------|--------|--------|
| `~/.local/bin/terminal-widget` | `/Applications/TerminalWidget.app/Contents/MacOS/TerminalWidget` (Brett Terpstra's Terminal Widget, Mac App Store) | darwin **and** `.personal` — a Mac App Store purchase tied to the personal Apple ID; gated so other machines don't get a dangling symlink |

Verified that invoking through the symlink behaves identically to invoking the bundle
binary directly (some `.app` binaries resolve their bundle from the executable path and
break behind a symlink — this one does not).

**Completions:** `dot_config/zsh/completions/` → `~/.config/zsh/completions/` is a
chezmoi-managed `fpath` entry for tools that generate their own completion scripts. The
`.zshrc` prepends it to `FPATH` **before** `compinit` (fpath is only scanned at compinit
time, so order matters). Do **not** use a tool's own `--install` flag — Terminal Widget's
writes to `~/.zsh/completions/`, which is neither on this setup's fpath nor managed by
chezmoi. Generate to stdout into the source tree instead:

```bash
terminal-widget completions --shell zsh --name terminal-widget --stdout \
  > "$(chezmoi source-path)/dot_config/zsh/completions/_terminal-widget"
```

The checked-in script is a **generated snapshot** — regenerate it with the command above
after an app update adds or renames flags.

**Widget recipes:** the `tw-*` scripts (`tw-memory`, `tw-energy`; darwin + personal, launchd-scheduled) and every Terminal Widget gotcha (sandboxed CLI can't read files, colour only via ANSI, no stacked charts, why PNGs can't be scheduled, energy is a score not watts) live in [`docs/macos-terminal-widget.md`](docs/macos-terminal-widget.md). Read it before adding or changing a `tw-*` recipe.

### Security Tools
- **tirith** - Terminal security tool that guards against URL/ANSI injection attacks
  - macOS: Installed via Homebrew tap as `sheeki03/tap/tirith` (see "Tap-based formulae" rule above)
  - Windows: Installed via Scoop (`scoop bucket add tirith https://github.com/sheeki03/scoop-tirith && scoop install tirith`)
  - Initialized in shell via `eval "$(tirith init)"` (zsh) or `Invoke-Expression (& tirith init powershell)` (PowerShell)
  - **Claude Code MCP**: Registered user-scope on personal machines by the `run_once_after_01-install-cli-tools` scripts via `claude mcp add --scope user tirith -- tirith mcp-server` (a `mcpServers` key in settings.json is NOT honored by Claude Code) — provides `tirith_check_command`, `tirith_check_url`, `tirith_scan_file`, etc.
  - **Claude Code PreToolUse hook**: `tirith setup claude-code --scope user` (run by the same cli-tools scripts on any machine with tirith) installs `~/.claude/hooks/tirith-check.py` and merges a `PreToolUse` Bash hook into `~/.claude/settings.json`, so every command Claude runs is vetted by `tirith check` before execution (fail-closed; set `TIRITH_FAIL_OPEN=1` to fail open). The `~/.zshrc` append it also makes is inert under ZDOTDIR.

### AI/LLM Tools
- **rtk** - Claude Code output compressor (intercepts common dev commands and filters their output before it reaches Claude's context, ~60-90% token reduction)
  - macOS/Linux: Installed via official Homebrew formula (`brew "rtk"` in Brewfile, no tap needed)
  - Windows: Not in Scoop. Always installed from GitHub releases via `.chezmoiexternal.toml.tmpl` (outside the `.portable` gate, since the Scoop path can't supply it). Lands at `~/.local/bin/rtk.exe`
  - **Claude Code hook**: `run_once_after_01` runs `rtk init -g --auto-patch --hook-only` to register the `Bash` PreToolUse hook in `~/.claude/settings.json`. Flags chosen so the install is non-interactive and doesn't add `RTK.md` / `@RTK.md` to the global CLAUDE.md (the hook works transparently — Claude doesn't need to know rtk exists)
  - **Bypass for one command**: rtk's matchers are pattern-based; off-pattern variants pass through. Run `git -P status` or pipe through `cat` to skip rewriting. Full removal: `rtk init -g --uninstall`. There is no `RTK_HOOK_DISABLE` env var

### Template Variables
When editing `.tmpl` files, these variables are available:
- `.chezmoi.hostname` - Machine hostname
- `.chezmoi.os` - Operating system (darwin, linux, windows)
- `.chezmoi.arch` - Architecture (amd64, arm64)
- `.personal` - Boolean for personal machines (enables secrets)
- `.work` - Boolean for work machines (on Windows, always implies `.portable`)
- `.ephemeral` - Boolean for temporary/cloud environments
- `.headless` - Boolean for machines without display
- `.name`, `.email` - User identity (varies by machine type)

### Chezmoi Scripts (`.chezmoiscripts/`)
Scripts that run automatically during `chezmoi apply`:
- `run_once_before_install-homebrew.sh.tmpl` - Installs Homebrew (first run only)
- `run_onchange_after_00-install-packages.sh.tmpl` - Installs Brewfile/Scoopfile packages (when package files change)
- `run_once_after_01-install-cli-tools.sh.tmpl` - Installs Claude Code, Shell Sage, nvim plugins, wires rtk hook (macOS/Linux)
- `windows/run_once_before_install-portable-shells.ps1.tmpl` - Portable Windows only: PowerShell 7 zip → `~/.local/opt/pwsh` (skipped when the system MSI install at `$env:ProgramFiles\PowerShell\7\pwsh.exe` exists — that copy is IT/Microsoft-Update managed and already on the machine PATH), Windows Terminal via `winget --scope user` (else portable zip → `~/.local/opt/windows-terminal`)
- `windows/run_once_after_01-install-cli-tools.ps1.tmpl` - Installs Claude Code, Tirith (Scoop only), psmux, nvim plugins (if nvim exists), wires rtk hook (Windows). All Windows `.ps1` scripts run via `[interpreters.ps1]` with a process-scoped `-ExecutionPolicy Bypass`, so a Restricted policy on a work machine doesn't block them; the machine's policy is never changed.
- `darwin/run_once_after_configure-macos.sh` - Configures macOS preferences
- `run_*_02` … `run_after_10` — the Mac mini stack (AdGuard Home, pmset, DNS loopback, Colima, Tailscale Serve, Shoko, Jellyfin keep-alive, RustDesk server), all gated to `rishi-macmini-2020`. Per-script details, including the `docker` CLI linkage gotcha: [`docs/mac-mini.md`](docs/mac-mini.md#chezmoi-scripts).

### Windows Portable Mode (`.chezmoiexternal.toml.tmpl`)
Used on **every work machine** (the template forces `.portable = true` when `.work`, even if Scoop is on PATH), on personal machines with `DOTFILES_PORTABLE=1`, and as the fallback when Scoop is unavailable. Downloads pre-built binaries directly from GitHub releases to `~/.local/bin`, which is added to PATH in the PowerShell profile. Covers: rg, fd, bat, fzf, zoxide, starship, lsd, jq, yq, gh, duf, fastfetch, ruff — plus the Hack Nerd Font (portable mode only; Scoop's `nerd-fonts/Hack-NF` owns fonts otherwise, and installing both ways made them fight over the same HKCU registry names). Note: nvim, navi, and tirith are NOT included in portable mode (decided 2026-10 for the work tool set). Also installed on portable machines: git/chezmoi (bootstrap), uv/uvx (Astral), Claude Code, psmux, PowerShell 7 (zip, unless a system MSI install already exists), Windows Terminal. Deliberately excluded: language toolchains (go, rustup, nodejs), rclone, yt-dlp, broot, btop, and the personal GUI apps. Anything new added here must be per-user and need no admin; `scripts/uninstall.ps1` must learn every new path and PATH entry.

**uv / uvx exception:** Used to be in the list above, but `uv.exe` gets file-locked on Windows during `chezmoi apply` (commit `0a8b52c`). `.chezmoiignore` now blocks `.local/bin/uv.exe` and `.local/bin/uvx.exe` on all Windows targets. Install paths now: Scoop (`main/uv`) on non-portable Windows; the official Astral installer (`irm https://astral.sh/uv/install.ps1 | iex`) run from `windows/run_once_after_01-install-cli-tools.ps1.tmpl` on portable Windows. The Astral installer manages its own replacement logic, so it doesn't trigger the file-lock that prompted the chezmoi-external removal.

**Always-on Windows externals (regardless of `.portable`):** rtk is installed from GitHub releases on every Windows machine because rtk-ai publishes no Scoop manifest. Listed outside the `.portable` block in `.chezmoiexternal.toml.tmpl`.

### Package Management
- `dot_Brewfile.tmpl` → `~/.Brewfile` - Homebrew packages for macOS/Linux (templated; supports per-machine gating via `{{ if .personal }}` etc.)
- `dot_Scoopfile.tmpl` → `~/.Scoopfile` - Scoop packages for Windows
- Packages auto-install when package files change via `run_onchange` scripts. The Brewfile install script reads the rendered `~/.Brewfile`, not the template source.

**Tap-based formulae:** Always use the fully qualified `tap/formula` name in the Brewfile when adding entries from a third-party tap. `brew bundle` resolves unqualified `brew "name"` lines against the formula index loaded at startup, which doesn't include taps added later in the same Brewfile, so a fresh-machine apply will fail with `No available formula`. Examples in this repo: `sheeki03/tap/tirith`, `run-llama/liteparse/llamaindex-liteparse`.

**Windows package manager policy:** On Scoop machines (personal), use Scoop exclusively — no npm, cargo, winget, or other package managers as alternatives for CLI tools. Work/portable machines never use Scoop: CLI tools come from GitHub releases; `winget --scope user` is allowed only for git, chezmoi, and Windows Terminal (each with a portable fallback).

**Scoop installer gotcha:** get.scoop.sh's `Exit-Install` calls a bare `break` when run through `iex`, which unwinds through any `try/catch` and silently ends the *calling* script. `install.ps1` therefore downloads it and runs it as a `-File` child process (where it uses `exit`), after first checking the execution policy.

**Homebrew gotchas** (full detail in [`docs/homebrew-gotchas.md`](docs/homebrew-gotchas.md); read it before upgrading casks or acting on a brew warning):
- Never pass `--greedy`; plain `brew outdated --cask` already handles self-updating casks, and `--greedy` reports stale versions.
- Casks that `sudo` during upgrade (`tailscale-app`, `macfuse`, pkg/system-extension casks) quit the app *before* failing non-interactively. Hand the user `! sudo -v && brew upgrade --cask <name>` instead of running them.
- Ignore the `libtiff` ⇄ `webp` circular-dependency hint; never run its suggested `--ignore-dependencies --force` uninstall.
- After a macOS major upgrade, `onyx` needs `brew reinstall --cask onyx`.

### AI Parity (Claude ↔ Codex Skill Sync)

**Read [`ai-parity/SPEC.md`](ai-parity/SPEC.md) before modifying Claude or Codex skills.** The `ai-parity/` directory is a manifest-driven layer that keeps selected Claude Code and Codex configuration semantically aligned. Canonical content is human-authored under `ai-parity/`; the parity engine renders it into checked-in chezmoi source trees. [`ai-parity/README.md`](ai-parity/README.md) is the shorter workflow guide.

**Ownership — where to edit:**

| Path | Role |
|---|---|
| `ai-parity/shared/**` | Canonical content for both tools — the default place for cross-tool changes |
| `ai-parity/adapters/**` | Tool-specific variants of shared content (e.g. Codex `SKILL.md` overrides) |
| `ai-parity/contracts/**` | Codex-native config (`AGENTS.md`, agent TOML, rules, profiles) |
| `ai-parity/manifest.toml` | Ownership, mappings, render policy, review acknowledgements |
| Non-migrated `dot_claude/**` | Legacy Claude-owned source (still edited directly) |

**Generated — never hand-edit:** `dot_codex/**`, `dot_agents/**`, `ai-parity/generated-state.json`, and these migrated `dot_claude/skills/` roots: `git-commit`, `keynote`, `llm-pdf-processing`, `matlab`, `matlab-runner`, `pdf-chunk`, `rex-servers`, `scientific-figures`, `smolvm-sandbox`, `socratic-tutor`, `zotero`. Two Claude-owned sources are additionally *rendered* to Codex (edit the Claude side, then sync): `dot_claude/skills/gemini-billing-blocks` and `dot_claude/skills/learned` (→ `dot_agents/skills/learned-patterns/references`). If a useful edit already landed in a rendered target, import it with `dots ai propose` — do not treat the rendered file as source.

**Quick decision guide:** shared behavior → `shared/`; tool-specific expression → `adapters/`; Codex-native config → `contracts/`; legacy Claude skill → its `dot_claude/` path; edit found in rendered output → proposal; runtime memory worth keeping → `dots ai memories scan` then curate.

**Commands** (run via `dots ai …`; requires `uv`):

| Command | Purpose |
|---|---|
| `dots ai status` / `diff` | Inspect parity state / pending render changes (read-only) |
| `dots ai sync` | Dry run (default). `--write` renders into chezmoi source — **never** applies to `$HOME` |
| `dots ai verify` | Check manifest, digests, inventory, and generated outputs |
| `dots ai propose --from claude\|codex NAME` | Turn a rendered-target edit into a review proposal |
| `dots ai proposals list\|show\|accept\|resolve\|reject ID` | Review intake (accept = direct-shared only, atomic transaction) |
| `dots ai doctor` → `repair TXN --finish\|--rollback` | Diagnose / recover an interrupted write |
| `dots ai reconcile --after-merge` | Regenerate derived files after resolving canonical Git conflicts |
| `dots ai hooks install` | Opt-in Git hooks (pre-commit blocks stale parity commits and turns staged rendered-target edits into proposals) |
| `dots ai memories scan --from claude\|codex` | Create local review proposals from runtime memories |

**Gotchas:**
- Every top-level `dot_claude/skills/` directory and every `dot_claude/agents/*.md` **must** have a `[[skills]]`/`[[agents]]` entry in `manifest.toml` — the inventory check fails closed on unlisted (or stale) names.
- Editing a `[[reviews]]` source (`dot_claude/CLAUDE.md`, `dot_claude/skills/verify/`, `dot_claude/agents/code-reviewer.md`, `dot_claude/agents/debugger.md`) stales its `acknowledged_digest`. Review the Codex counterpart still matches in spirit, then update the digest that the `verify` failure prints.
- Adapted skills (`matlab-runner`, `zotero`, `pdf-chunk`) have full Codex `SKILL.md` overrides — a general change to the canonical `SKILL.md` must be reviewed against the adapter too. Bundled scripts stay shared byte-for-byte.
- Never touch parity runtime state: `ai-parity/.proposals/`, `.transactions/`, `.sync-journal.json`, `.sync-lock` (git- and chezmoi-ignored; schemas enforced by the normal commands).
- `dot_claude/skills/pdf` is protected licensed content — never a parity input, adapter, or destination (the Codex `pdf` skill under `adapters/skills/pdf` is independently authored).
- Shared scripts use manifest-declared `literal_*` source names (e.g. `literal_run_matlab.sh` → `run_matlab.sh`), deploy as `0644` non-executables, and are invoked with `uv run`.
- Parity sync and home deployment are separate review boundaries: after `dots ai sync --write`, deployment is still an explicit `chezmoi diff` → `chezmoi apply`.

### Antigravity (`agy`) Configuration & 3-Way Skill Parity
Antigravity shares global customizations across the CLI (`agy`), Antigravity 2.0 App, and IDE from `~/.gemini/config/`, managed under `dot_gemini/`:

| Source Path | Target | Purpose |
|---|---|---|
| `dot_gemini/config/symlink_skills.tmpl` | `~/.gemini/config/skills` | Symlink to `~/.agents/skills` on Unix (NTFS junction via `run_once_after_01` on Windows) — zero-duplication 3-way skill parity with Claude Code & Codex (inherits `.chezmoiignore` OS/personal gates) |
| `dot_gemini/config/rules/AGENTS.md.tmpl` | `~/.gemini/config/rules/AGENTS.md` | Includes `ai-parity/contracts/AGENTS.md` (single source of truth with Codex, review-linked to `dot_claude/CLAUDE.md`) |
| `dot_gemini/config/mcp_config.json.tmpl` | `~/.gemini/config/mcp_config.json` | Global MCP servers; gated on `.personal` (`tirith` and `superlogical` at `superlogical.com/rex/community-mcp`) |
| `dot_gemini/config/plugins/symlink_i-have-adhd.tmpl` | `~/.gemini/config/plugins/i-have-adhd` | Symlink to `{{ .chezmoi.sourceDir }}/i-have-adhd` on Unix (NTFS junction on Windows) so the pinned submodule SHA stays authoritative |
| `dot_gemini/config/hooks.json.tmpl` | `~/.gemini/config/hooks.json` | `PreToolUse` guardrails: `block_arbitrary_docs.py` (blocks arbitrary `.md`/`.txt` writes while allowing `artifactDirectoryPath`/`brain/`, `skills/`, `memory/`, `rules/`, `docs/`, and standard doc names) and `tirith_check.py` (vets `run_command` via `tirith check`, pass-through when `tirith` is absent) |
| `dot_gemini/antigravity-cli/create_settings.json.tmpl` | `~/.gemini/antigravity-cli/settings.json` | `create_`-prefixed default seed (`colorScheme`, `toolPermission`, `statusLine`, and personal `mcp(tirith/*)` allow rule) for fresh machines; existing machines keep live `/settings` and `trustedWorkspaces` |
| `dot_gemini/antigravity-cli/executable_statusline.{sh,ps1}` | `~/.gemini/antigravity-cli/statusline.{sh,ps1}` | Live TUI statusline showing git status, context `%`, active model, and 5h/weekly quota `%` + reset timer |

Runtime state (`~/.gemini/antigravity-cli/brain/`, `builtin/`, `antigravity/`, `antigravity-ide/`, OAuth/credentials/caches) is excluded in `.chezmoiignore` and never managed. On personal machines, the `run_once_after_01-install-cli-tools` scripts also register `tirith` and `superlogical` (Rex) with both Claude Code (`claude mcp add --scope user ...`) and Codex (`codex mcp add ...`, when `codex` is installed; Codex OAuth requires running `codex mcp login superlogical` interactively once).

### Claude Code Skills
Skills are synced via chezmoi to `~/.claude/skills/`. Included skills, by category:

**Documents & files:** `pdf`, `pdf-chunk` (large PDFs without filling context), `xlsx`, `pptx`, `docx`, `doc-coauthoring`, `theme-factory`

**Development workflow:** `plan`, `tdd`, `code-review`, `build-fix`, `verify`, `checkpoint`, `e2e`, `eval`, `test-coverage`, `refactor-clean`, `orchestrate`, `update-codemaps`, `update-docs`, `learn`, `session-wrap`, `skill-creator`

**Languages:** `typescript` (TS/JS patterns moved out of the global CLAUDE.md; auto-loads for `.ts`/`.tsx`/`.js`/`.jsx` work)

**Research & science:** `academic-review` (papers/proposals review), `matlab` (R2025a patterns + the personal `+thz` package), `matlab-runner` (headless script execution), `zotero` (local-library citation lookup; **personal machines only**)

**macOS app integrations (darwin-only via `.chezmoiignore`):** `things` (Things 3), `fantastical` (calendar), `keynote` (presentations; **also personal-only**)

**Parity-generated skills:** `git-commit`, `keynote`, `llm-pdf-processing`, `matlab`, `matlab-runner`, `pdf-chunk`, `rex-servers`, `scientific-figures`, `smolvm-sandbox`, `socratic-tutor`, and `zotero` are rendered from `ai-parity/shared/skills/` — edit the canonical source (and adapter, if any), then `dots ai sync --write`. See "AI Parity" above.

**Adding more skills from the marketplace:**
```
/plugin marketplace add anthropics/skills              # Register marketplace (one-time)
/plugin install example-skills@anthropic-agent-skills  # Install a bundle
```

**Custom skills:** Create a folder with a `SKILL.md` file containing YAML frontmatter (`name`, `description`) and markdown instructions. Decide placement first: a skill shared with Codex goes in `ai-parity/shared/skills/` with a `[[shared_artifacts]]` manifest entry; a Claude-only skill goes in `dot_claude/skills/` **and requires** a `[[skills]]` entry (`mode = "planned"`) in `ai-parity/manifest.toml` — the parity inventory check fails without one. Then `dots ai sync --write` and `dots ai verify`.

### Claude Code Plugins
Third-party plugins are registered in `dot_claude/create_settings.json.tmpl` via the
`extraKnownMarketplaces` + `enabledPlugins` keys. Because of the `create_` prefix this
only reaches **fresh** machines — an existing machine needs the two commands by hand:

```bash
claude plugin marketplace add "$(chezmoi source-path)/i-have-adhd"
claude plugin install i-have-adhd@i-have-adhd
```

| Plugin | Source | Notes |
|--------|--------|-------|
| `i-have-adhd` | `i-have-adhd/` submodule (`github.com/ayghri/i-have-adhd`) | ADHD-friendly output shaping. Opt-in via `/i-have-adhd` (`disable-model-invocation: true`); "stop adhd mode" ends it. Optional always-on flag: `~/.claude/.i-have-adhd-always` |

**The marketplace points at the source tree, not GitHub.** The template renders
`{{ .chezmoi.sourceDir }}/i-have-adhd` (backslash-escaped for Windows, same treatment as
`statusLine`) so the path resolves per-machine and the **pinned submodule SHA stays
authoritative**. Using `ayghri/i-have-adhd` as the source instead would have Claude clone
upstream separately and float on latest, defeating the pin. The directory is
`.chezmoiignore`d so it is never deployed into `$HOME`, and `chezmoi init` defaults
`--recurse-submodules` to true, so a fresh clone populates it before `apply` runs.

**Stay pinned — this is deliberate, not neglect.** The plugin registers a `SessionStart`
hook (`hooks/always-on.sh`, matcher `startup|resume|clear|compact`) that runs shell in
*every* session in *every* project. Upstream is fast-moving and multi-author (~50 commits
in 30 days; 17 of the last 50 commits were merged external PRs), so auto-following would
execute unreviewed third-party shell. The only upside would be fresher output-*formatting*
rules — not worth giving up the review boundary. Bump deliberately, reading the
executable surface first:

```bash
cd "$(chezmoi source-path)/i-have-adhd"
git fetch origin
git log --oneline HEAD..origin/main -- hooks/ scripts/   # review executable changes FIRST
git checkout origin/main
dots git add i-have-adhd && dots git commit -m "chore: bump i-have-adhd to <sha>"
```

Not routed through ai-parity: upstream ships its own `.codex-plugin/` and `.agents/`
manifests, so parity would duplicate work the author already does.

### Learned Skills
Extracted patterns and project-specific knowledge live in `dot_claude/skills/learned/` and sync via chezmoi to `~/.claude/skills/learned/`. These are reference files (not invocable commands) created by the `/learn` skill during sessions.

**Important:** After `/learn` creates a new file in `~/.claude/skills/learned/`, it must be explicitly added to chezmoi, rendered to Codex, and committed to sync across machines. The `learned/` collection is a parity source rendered to `dot_agents/skills/learned-patterns/references/`, so run `dots ai sync --write` and commit the regenerated Codex copies alongside:
```bash
dots add ~/.claude/skills/learned/<new-file>.md
dots ai sync --write   # renders the Codex copy under dot_agents/
dots git add -A && dots git commit -m "feat: add learned skill <name>"
dots git push
```

Current learned files:
- **andor-sdk-dll-lifecycle.md** — Never force-kill Python holding Andor SDK handles (`atmcd64d.dll` / `ShamrockCIF.dll`); avoids `DRV_NOT_AVAILABLE` DLL lockups
- **windows-phantom-usb-devices.md** — Recovering Andor USB instruments that show as phantom (`CM_PROB_PHANTOM`) devices in Windows Device Manager
- **mockobject-attribute-getattr-trap.md** — Python mock `__getattr__` trap
- **qt-test-window-close-blocking-shutdown.md** — Qt test window close blocking shutdown
- **powershell-utf8-bom-em-dash.md** — ASCII-only in `*.ps1.tmpl`: PowerShell 5.1 mis-decodes UTF-8 without BOM and em-dashes break parsing
- **homebrew-cask-sudo-abort.md** — `brew upgrade --cask` quits the app *before* the `sudo` step that fails non-interactively, leaving a service down; also why `--greedy` lies about self-updating casks
- **homebrew-circular-dep-false-hint.md** — Homebrew's "stale keg tab data" circular-dependency advice is often wrong (`libtiff` ⇄ `webp` is real); verify before running the destructive suggested fix
- **powershell-bash-interop.md** — Inline `powershell -Command` from bash mangles `$_` and other PowerShell variables; write a `.ps1` and invoke it instead. Also: a hidden `desktop.ini` blocks removing "empty" Windows directories

> MATLAB/TA patterns formerly listed here were consolidated into the **matlab** skill (`dot_claude/skills/matlab/`): `fft.md`, `performance.md`, `plotting.md`, `style-guide.md`, `ta.md`.

## Mac Mini (`rishi-macmini-2020`)

The mini hosts LAN DNS (AdGuard Home), Colima/Docker (Shoko, RustDesk), Jellyfin, and Tailscale Serve. Read the relevant runbook before touching it:

- [`docs/mac-mini.md`](docs/mac-mini.md) — AdGuard Home setup and manual checklist, "LAN devices aren't being filtered" troubleshooting, the decided LAN-vs-roaming DNS design (do **not** route AGH over Tailscale; keep Tailscale Override DNS off), the age-encrypted AGH seed, fresh-machine rebuild, reboot/service recovery with post-reboot checks, and per-script details.
- [`docs/shoko-jellyfin.md`](docs/shoko-jellyfin.md) — the Shoko → Shokofin → Jellyfin anime stack.

## Testing

Run tests to verify setup:
```bash
dots test                    # Via dots command
bash scripts/test.sh         # Direct execution
DOTFILES_CI=1 bash scripts/test.sh   # CI mode: skips checks that assume a fully bootstrapped machine
```

CI (GitHub Actions, on push/PR to `main`) runs on macOS, Ubuntu, and Windows:
each platform does an unmasked `chezmoi init → diff → apply
--exclude=scripts,externals → verify` (always with explicit `--source`; init
does not persist it) plus `test.sh` in CI mode. The lint job shellchecks all
`.sh` files at warning severity (blocking) and the rendered `.sh.tmpl`
scripts at error severity; a templates job renders every `.tmpl` with the
non-personal CI profile, so an ungated 1Password call fails the build.
`GITHUB_TOKEN` is exported workflow-wide for chezmoi's `gitHub*` template
functions.

An `ai-parity` job additionally runs `ai_parity.py verify` plus the engine's
unit tests (`unittest discover -s ai-parity/tests`), and each OS job runs
`test_chezmoi_deploy.py`, which applies only the generated parity source paths
into an isolated temporary home and checks the full deployed inventory, bytes,
modes, and a second idempotent apply.
