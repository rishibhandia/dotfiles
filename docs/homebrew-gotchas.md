# Homebrew gotchas

Moved out of the repo `CLAUDE.md`; a short summary stays under "Package Management" there.

**Cask upgrades that need `sudo` (bites hardest on the mini):** some casks — `tailscale-app`, `macfuse`, anything installing a pkg or system extension — shell out to `sudo` during uninstall-then-reinstall. In a non-interactive shell that fails with `sudo: a terminal is required`, but **only after brew has already quit the running app**. On the mini that means the service stays down and the upgrade never completes. Symptom seen 2026-08-02: `brew upgrade --cask tailscale-app` quit Tailscale, failed at the sudo step, and left the mini off the tailnet (AGH/LAN DNS was unaffected — it's a LaunchDaemon and doesn't route through Tailscale). Run these yourself with a `! sudo -v && brew upgrade --cask <name>` rather than delegating them, and prefer doing them when you're physically at the machine.

**Don't pass `--greedy` — the default already handles self-updating casks.** Casks flagged `auto_updates: true` (e.g. `tailscale-app`) are *excluded* from plain `brew outdated --cask` / `brew upgrade --cask` by design, because the app updates itself. `--greedy` overrides that and drags them back in, where brew compares against its own stale install receipt: on 2026-08-02 it reported `tailscale-app 1.62.1 != 1.98.10` while the running app and system extension were actually **1.98.8**. Acting on that triggered the sudo-abort above and took the mini off the tailnet — caused entirely by the flag, not by anything wrong with the install.

| Invocation | Includes |
|---|---|
| `brew outdated --cask` | normal casks only — **use this** |
| `--greedy` | everything, incl. self-updaters — avoid |
| `--greedy-auto-updates` | only self-updating casks |
| `--greedy-latest` | only `version :latest` casks (the useful middle ground: they never show as outdated otherwise) |

If you do need to know a self-updating app's real version, ask the app, not brew: `tailscale version`, `systemextensionsctl list | grep -i tailscale`.

**`libtiff` ⇄ `webp` circular dependency warning is cosmetic — do NOT run the suggested fix.** `brew bundle check` prints "Formulae dependency graph sorting found a circular dependency: libtiff, webp" and suggests `brew uninstall --ignore-dependencies --force libtiff webp`. **Ignore it.** The cycle is real and intentional upstream, not stale keg-tab data: `libtiff.dylib` links `libwebp` (WebP codec) and webp's `cwebp`/`dwebp`/`img2webp` link `libtiff` (TIFF I/O). Installed receipts already match the current formula definitions, so a reinstall pours identical bottles and the warning returns — while `--ignore-dependencies --force` temporarily breaks ~19 dependents (`qt`, `mpv`, `poppler`, `deno`, `yt-dlp`, `librsvg`, `gtk4`, `libheif`…). `brew doctor` reports no linkage problems and `brew bundle check` still returns "satisfied". It only affects Homebrew's topological sorter.

**Version-locked casks:** `onyx` ships a separate build per macOS major version (the cask URL carries the version, e.g. `/download/26/OnyX.dmg`) and declares `depends_on macos`. Homebrew picks the right build from the running OS automatically, but after a macOS major upgrade you need `brew reinstall --cask onyx` — `brew upgrade` won't switch builds on its own if the cask version string hasn't changed.
