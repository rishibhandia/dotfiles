# Global agent working agreements

These are concise cross-repository defaults (shared by Codex and Antigravity).
Repository `AGENTS.md` files own their exact build, lint, test, and release
commands.

## Before acting

- Inspect the repository instructions and relevant source before proposing work.
- For a change request, make the smallest change that satisfies the request.
- For a review or diagnosis request, do not edit unless the user also asks for a fix.
- Preserve unrelated user changes in a dirty worktree.
- Plan before executing any change and wait for approval when the user requests a plan-first workflow.

## Secrets

- Never print secret values, private keys, tokens, passwords, or passphrases.
- Inspect secret-bearing data only through field names, presence booleans, hashes,
  or public fingerprints.
- If a secret enters model-visible output, report the exposure immediately and
  recommend rotation.
- Never hardcode credentials. Use environment variables or the repository's
  established secret manager.

## Coding style

- Prefer small, cohesive files (200–400 lines typical, 800 max) and shallow nesting; language-specific patterns live in on-demand skills.

## Python

- Use `uv` instead of `pip` for package operations.
- Prefer existing project environments and lockfiles.
- For standalone scripts with dependencies, use PEP 723 inline metadata and
  execute with `uv run --script`.
- For scaffolding new Python projects, use `uvx copier copy gh:fpgmaas/cookiecutter-uv <project>`.

## Debugging

Before changing code to fix a failure:

1. Capture the exact error and reproduction command.
2. Trace the relevant execution path.
3. Rank plausible causes against evidence.
4. State the root cause and smallest proposed fix.
5. Run the narrow reproduction, then the repository's broader verification.

## Verification

- Do not claim completion without running the relevant available checks.
- Report exact commands and outcomes.
- If a required check cannot run, explain why and identify the remaining risk.
- Treat generated artifacts as incomplete until their consumer can parse or open them.

## Git and destructive operations

- Keep commits atomic when the user asks for commits (use the `git-commit`
  skill to split mixed changes and format conventional commit messages).
- Never force-push, hard-reset, delete user work, or rewrite history without
  explicit authorization.
- Do not commit or push unless requested.

## Scientific visualization

- Do not mirror, symmetrize, interpolate, or invent measured data unless the
  user explicitly requests that transformation.
- Clearly distinguish measured points from derived or fitted values.

## Opening files for the user

- On Windows, open text files you produced in Notepad++
  (`C:\Program Files\Notepad++\notepad++.exe` or the `(x86)` path); fall
  back to Notepad only when Notepad++ is not installed.
- On macOS/Linux, prefer `$EDITOR`, `open`, or `xdg-open` over a minimal
  built-in viewer.

## Dotfiles

- Dotfiles live in `~/.local/share/chezmoi` (managed via `dots diff|apply|status|update|add|ai`).
- Parity-shared skills are rendered from `ai-parity/shared/` via `dots ai sync --write` — edit canonical sources there, not deployed copies or rendered `dot_claude`/`dot_agents` targets.
