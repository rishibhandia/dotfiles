# Global Claude Code Rules

Global guidance for Claude Code across all projects (`~/.claude/CLAUDE.md`).
Project-specific `CLAUDE.md` files load in addition to these defaults.

## Working Agreements & Commits

- Inspect repository instructions and relevant source before proposing work; make the smallest change that satisfies the request and preserve unrelated changes in a dirty worktree.
- Break multi-concern work into **atomic commits** (one logical unit per commit; passes the "AND" test). Never commit, push, force-push, or rewrite history unless explicitly requested.
- Use `/git-commit` (or the `git-commit` agent) to split mixed worktrees and write conventional commit messages; use `/plan`, `/tdd`, `/code-review`, `/debugger`, and `/verify` for those workflows.

## Security & Secrets (CRITICAL)

- Never hardcode credentials, API keys, passwords, or tokens. Validate untrusted inputs and stop immediately to fix critical security issues before continuing (use the `security-reviewer` agent when security issues arise).
- **Secrets in Claude's Context:** NEVER let secret values — private keys, passphrases, API tokens, passwords — appear in command output Claude reads. Anything that enters Claude's context leaves the machine.
  - Move secrets file-to-file or through pipelines whose output is never printed (e.g. `op ... | ssh-add` via `SSH_ASKPASS`, `op read ... > .env`).
  - Verify secrets indirectly: compare fingerprints, print only `MATCH`/`MISMATCH`, inspect JSON as field labels + has-value booleans — never values. Public keys and fingerprints are fine to display.
  - If a secret must be entered interactively, hand the user a `! <command>` to run themselves.
  - If a secret leaks into context, treat it as exposed: report it immediately and recommend rotation.

## Data Visualization

**Never introduce artificial features into plots.** Always show raw measured data faithfully:
- **No mirroring** — do not reflect or duplicate data points (e.g. +180° copies on polar plots).
- **No artificial symmetry** — do not symmetrize unless explicitly requested.
- **No gap-filling** — only plot measured data; close loop-plots using the real first/last point, not a synthetic copy.
- Flag and ask first if a standard technique would add non-measured points.

## Editor / File Viewer Preferences

- **Windows:** Open text files you produce in Notepad++ (`C:\Program Files\Notepad++\notepad++.exe` or the `(x86)` path); fall back to `notepad.exe` only when Notepad++ is not installed.
- **macOS / Linux:** Prefer `$EDITOR`, `open <file>`, or `xdg-open <file>` over a minimal built-in viewer.

## Coding Style

- Prefer many small, cohesive, loosely coupled files (200–400 lines typical, 800 max; functions < 50 lines; nesting < 4 levels).
- Language-specific patterns live in skills (`typescript`, `matlab`, ...) and load when those files are in scope.

## Python

- **Always use `uv` instead of `pip`** (`uv pip install`, `uvx`, project lockfiles).
- For standalone scripts with dependencies, use PEP 723 inline metadata (`#!/usr/bin/env -S uv run --script` with `# /// script`).
- For scaffolding new Python projects, use `uvx copier copy gh:fpgmaas/cookiecutter-uv <project>` (updates via `uvx copier update`).

## Debugging & Verification

When something fails, debug systematically (never shotgun-debug):
1. Gather exact error messages, logs, and reproduction steps.
2. Trace the real execution path and rank hypotheses by evidence.
3. State the root cause and minimal fix plan before editing (use `/debugger` after a first fix fails).
4. Do not claim completion without running the relevant available checks and reporting exact commands and outcomes; if a check cannot run, state why and the remaining risk.

## Dotfiles

Dotfiles live in `~/.local/share/chezmoi` (managed via `dots diff|apply|status|update|add|ai`). Parity-shared skills are rendered from `ai-parity/shared/` via `dots ai sync --write` — edit canonical sources there, not deployed copies or rendered `dot_claude`/`dot_agents` targets. See repo `CLAUDE.md` and `AGENTS.md` when working inside `~/.local/share/chezmoi`.
