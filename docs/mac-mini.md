# Mac mini (`rishi-macmini-2020`)

Runbooks for the always-on mini, moved out of the repo `CLAUDE.md`.

## Chezmoi scripts

All gated to `rishi-macmini-2020`.

- `run_once_after_02-install-adguardhome.sh.tmpl` - Installs AdGuard Home on the Mac mini (LAN DNS host) — gated to `rishi-macmini-2020`
- `run_once_after_03-configure-mini-always-on.sh.tmpl` - `pmset` 24/7 settings for the Mac mini — gated to `rishi-macmini-2020`
- `run_after_04-set-mini-dns-loopback.sh.tmpl` - Points the Mac mini's resolver at `127.0.0.1` once AGH is answering — gated to `rishi-macmini-2020`. Runs on every apply and converges: after the AGH first-run wizard, just `chezmoi apply`. When already converged it changes nothing and never prompts for sudo.
- `run_after_05-start-colima.sh.tmpl` - Runs Colima from its XDG location (`~/.config/colima`) with 4 CPU / 6 GiB and `/Volumes/Easystore` mounted **read-only** (so the Shoko container can read the anime library) — gated to `rishi-macmini-2020`. Replaces the old `brew services` approach with a chezmoi-managed LaunchAgent (`~/Library/LaunchAgents/com.rishi.colima.plist`, gated via `.chezmoiignore`) that pins `COLIMA_HOME` because Colima 0.10.x has flaky XDG auto-detection (`COLIMA_HOME` is also exported in `private_dot_zshenv.tmpl` for interactive shells). Runs on every apply (converges once colima is installed and the drive is mounted); creates the VM only if missing, **never deletes** an existing VM (that would wipe Docker named volumes such as Shoko's DB). Recreating the VM (e.g. to change mounts/resources) is a deliberate manual step: `colima delete && rm -rf ~/.colima` then re-run.
- `run_after_06-tailscale-serve.sh.tmpl` - Exposes the mini's services over Tailscale Serve (tailnet-only HTTPS), all under `https://<mini>.<tailnet>.ts.net`: Jellyfin on `:8443` (`localhost:8096`), Shoko on `:8111`, and the Showtime Finder at `/showtime` (`localhost:5151`) — gated to `rishi-macmini-2020`. Uses a dedicated HTTPS port instead of a path mount: Jellyfin double-prefixes its `BaseUrl` on redirects (e.g. `/jellyfin/System/Info/Public` → `/jellyfin/jellyfin/web/`), which browsers tolerate but native mobile apps don't. Requires the mini to already be logged into a tailnet; otherwise the script logs a notice and retries on the next apply.
- `run_after_07-install-shoko.sh.tmpl` - Runs **Shoko Server** as a Docker container (`ghcr.io/shokoanime/server`) on Colima — gated to `rishi-macmini-2020`. Shoko is the anime metadata/organization backend for Jellyfin's Shokofin plugin. Writes `~/.config/shoko/docker-compose.yml` then `docker compose up -d`. The anime drive is bind-mounted at its identical host path (`/Volumes/Easystore/Movies & Shows`, read-only) so Shokofin's host-side symlinks resolve without remapping; Shoko's own data lives in the `shoko-config` Docker named volume. API/UI on `127.0.0.1:8111` (localhost-only). Runs on every apply with a converged fast-path (compose unchanged + Shoko answering); also wires `~/.docker/config.json`'s `cliPluginsExtraDirs` so the brew docker CLI finds the Compose v2 plugin. See `docs/shoko-jellyfin.md` for the manual UI/API steps.
- `run_after_08-jellyfin-keepalive.sh.tmpl` - Loads a LaunchAgent (`~/Library/LaunchAgents/com.rishi.jellyfin.plist`) that watchdogs Jellyfin and relaunches it if it goes down — crash, reboot, or the macOS app's in-app "Restart" (which otherwise stops the server without relaunching) — gated to `rishi-macmini-2020`. Drives the real `.app` via `open` to keep its macOS file-access (TCC) permission to the external media drive.
- `run_after_10-install-rustdesk-server.sh.tmpl` - Runs the **RustDesk OSS server** (`hbbs` rendezvous + `hbbr` relay) as Docker containers on Colima — gated to `rishi-macmini-2020`. Self-hosted replacement for AnyDesk, whose free tier nags about commercial use when reaching a work machine. Writes `~/.config/rustdesk/docker-compose.yml` then `docker compose up -d`; converging fast-path like script 07. **Port binding is split by trust level:** the native ports (21115/tcp, 21116/tcp+udp, 21117/tcp) bind `0.0.0.0` so a router forward can reach them, while the WebSocket listeners (21118, 21119) bind **loopback only** — hbbs/hbbr trust `X-Real-IP`/`X-Forwarded-For` on those ports *without validating them*, so anything that reaches them directly can spoof a client IP. Only ever front them with a reverse proxy that sets those headers itself. Clients authenticate with the server's ed25519 public key (printed at the end of the script), so the native ports being reachable does not make this an open relay. `ALWAYS_USE_RELAY=N` keeps sessions on direct P2P where possible, keeping the mini's upstream out of the hot path.

**Note on the `docker` CLI:** scripts 07 and 10 both gate on `command -v docker`. Homebrew's `docker` formula was found *installed but unlinked* (2026-07-26), so `/opt/homebrew/bin/docker` was missing and **script 07 had been silently no-op'ing on every apply** — Shoko only stayed up because `restart: unless-stopped` kept the existing container alive. Fix is `brew link --overwrite docker`. If either script starts logging "docker not installed yet", check linkage before anything else.

## Mac Mini AdGuard Home Setup

The Mac mini (`rishi-macmini-2020`) hosts LAN-wide DNS via AdGuard Home. Most setup is automated by chezmoi scripts 02-04 (02/03 are `run_once`; 04 is `run_` and converges on every apply); the items below are the bits that genuinely can't live in chezmoi.

### What's automated by chezmoi
- **Install** AGH binary into `/Applications/AdGuardHome` (`run_once_after_02`)
- **Always-on** `pmset` settings so the mini doesn't sleep (`run_once_after_03`)
- **DNS loopback** — point the mini's resolver at `127.0.0.1` once AGH answers (`run_after_04`, converges on every apply)
- **Seed restore** — if `~/.local/share/adguardhome-seed/AdGuardHome.yaml` is present (decrypted from the age-encrypted source), `run_once_after_02` copies it to `/Applications/AdGuardHome/` so AGH boots fully configured (no first-run wizard)

### Manual checklist (one-time per machine / per Apple ID / per device)

**Router (Linksys MR7500, lives on the device, not chezmoi-able)**
- [ ] DHCP Reservation pinning the mini's MAC → `192.168.1.185` — Connectivity → Local Network → DHCP Reservations. **Pin the interface the mini actually uses** (wired `en0` = `14:98:77:49:6b:6d`, or Wi-Fi `en1` hardware MAC = `14:98:77:60:dc:a9`). If on Wi-Fi, **Private Wi-Fi Address must be OFF** for the home network first (see next item), otherwise the mini presents a randomized MAC that won't match the reservation.
- [ ] Static DNS 1 = `192.168.1.185`, DNS 2 + 3 empty — same screen, DHCP Server section. Use the *web UI* at `http://192.168.1.1`; the Linksys app hides this field on Hydra firmware

**On the mini — if connected via Wi-Fi rather than Ethernet**
- [ ] Private Wi-Fi Address OFF for the home network — System Settings → Wi-Fi → Details… → Private Wi-Fi Address → Off. macOS defaults this ON, which randomizes the MAC per-network and breaks the `.185` DHCP reservation. Wired Ethernet (`en0`) is never randomized and is preferred for an always-on DNS host.

**Per-Apple-ID** — apply to the iCloud account, not to chezmoi
- [ ] iCloud Private Relay off — Settings → [your name] → iCloud → Private Relay → Off. (Otherwise Safari bypasses local DNS for HTTPS.)

**Per-browser** — app-internal preference, gets clobbered if chezmoi'd
- [ ] Chrome: Settings → Privacy & Security → "Use secure DNS" → Off (or "With current service provider"). DoH inside Chrome bypasses the system resolver.
- [ ] Firefox: Settings → Privacy & Security → "DNS over HTTPS" → "Off"
- [ ] Edge: similar to Chrome — Settings → Privacy → "Use secure DNS" → Off

**Per-device on the LAN** — usually nothing required (DHCP hands DNS out to clients), but force a lease renewal after the router DHCP change so devices pick up the new DNS server right away.

### Troubleshooting: "LAN devices aren't being filtered"

Almost always a **reachability/addressing** problem, not AGH itself. AGH can be perfectly healthy (filtering correctly when queried directly) while clients get no filtering — because they're pointed at `192.168.1.185` and the mini has drifted off that IP.

**Diagnose in order (stop at the first failure):**

```bash
# 1. Is AGH running and filtering AT ALL? (query the loopback directly)
dig +short @127.0.0.1 doubleclick.net          # expect 0.0.0.0 → engine is fine
ps aux | grep '[A]dGuardHome'                   # expect the -s run process

# 2. Is the mini actually AT .185? (this is the usual culprit)
ipconfig getifaddr en0                          # wired — expect 192.168.1.185
ipconfig getifaddr en1                          # Wi-Fi — expect 192.168.1.185
dig +short +time=2 +tries=1 @192.168.1.185 doubleclick.net   # 0.0.0.0 = reachable+filtering; timeout = mini not at .185

# 3. Is the active interface presenting a randomized MAC?
ifconfig en1 | grep ether                       # if it's NOT 14:98:77:60:dc:a9, Private Wi-Fi Address is ON
networksetup -listallhardwareports              # maps en0/en1 → hardware MAC
```

**Root cause seen before (2026-06):** built-in Ethernet (`en0`) was unplugged → mini fell back to **Wi-Fi (`en1`) with Private Wi-Fi Address ON** → presented a randomized MAC (`b6:b6:…`) → router didn't match the reservation → mini got a *dynamic* lease (`192.168.1.28`) → nothing at `.185` → every client's DNS queries timed out and fell back to unfiltered upstream. AGH was healthy the whole time.

**Fix:** either plug in Ethernet (reclaims `.185` via the wired reservation), or turn Private Wi-Fi Address OFF and pin the Wi-Fi hardware MAC (`14:98:77:60:dc:a9`) to `.185`. Then renew leases / toggle Wi-Fi on affected clients so they stop using the cached dead resolver. Confirm via the AGH Query Log at `http://192.168.1.185:3000` populating as a client browses.

### DNS architecture: LAN vs roaming (the decided design)

**Decision (2026-07):** do **not** route AGH over Tailscale. Keep the split below. Rationale
below; this replaced an earlier plan to add AGH as a tailnet global nameserver, which
Tailscale blocks anyway (see "Why not AGH over Tailscale").

| Scope | Resolver | Notes |
|---|---|---|
| **LAN clients** | **AdGuard Home** on the mini (`192.168.1.185`), handed out by router DHCP | Self-hosted blocklists + unified query log. Set AGH's **upstream → NextDNS** so LAN also gets NextDNS filtering layered under AGH's own rules. |
| **Roaming / tailnet** | Per-device **NextDNS profile** (preferred), *not* Tailscale's global override | Filter roaming devices at the device level so you can add per-SSID exceptions (e.g. disable on the corporate Wi-Fi). Keep Tailscale's **Override DNS servers OFF** — see the tradeoff below. |
| **The mini itself** | AGH via MagicDNS fallback to `127.0.0.1` | Tailscale MagicDNS forwards non-`.ts.net` queries to the system default, which the loopback fix points at AGH. |

Two independent "NextDNS" roles — don't conflate them: **AGH's upstream = NextDNS**
(only affects queries that reach AGH, i.e. LAN) vs **Tailscale's global nameserver =
NextDNS** (roaming devices hit NextDNS *directly*, bypassing the mini entirely). They can
point at the same provider but are different layers.

**Why not AGH over Tailscale (why this is the right call, not a limitation we settled for):**
- **A self-hosted box can't be its own backup.** Whatever stays up when the mini is down must live *off* the mini — i.e. a cloud resolver. NextDNS already is that. Making AGH the roaming resolver would make all roaming DNS depend on the mini's uptime + tailnet reachability.
- **Tailscale won't allow it alongside NextDNS anyway.** With a **DoH** global nameserver configured (NextDNS is DoH), the admin console forces any *additional* nameserver to be **restricted to a search domain** (Split DNS) — you cannot add a second *global* one. Tailscale also does no health-checked failover between resolvers. (This is the "Restrict to domain won't turn off" wall hit in the console.)

**Why Tailscale "Override DNS servers" stays OFF (corporate-DNS tradeoff):** turning it ON
forces *all* DNS on every tailnet device to the global nameserver while Tailscale is
connected, **ignoring the local network's DNS**. That breaks resolution of
local/corporate internal names — intranet hosts, printers, and shares behind a private
DNS server (e.g. a private AD domain) return NXDOMAIN, so you can't reach them by name on
a work network. (`.local`/AirPrint printers still work — macOS/iOS resolve those via mDNS,
not the configured DNS server; it's *unicast* internal DNS that breaks.) The flip side:
with Override OFF, the global nameserver is largely *not* enforced on networks that hand
out their own DNS — which is why routing roaming filtering through Tailscale is a poor fit.
Conclusion: leave Override OFF and do roaming ad-filtering with a **NextDNS device
profile** instead (supports per-SSID/on-demand exceptions Tailscale's tailnet-wide toggle
can't). To opt a single device out of Tailscale DNS entirely: `tailscale set --accept-dns=false`.

**If you ever DO want self-hosted roaming DNS** (accepting the mini-uptime dependency): AGH can *serve* DoH itself. Enable AGH → Encryption with a TLS cert; Tailscale issues free `.ts.net` certs via `tailscale cert mini.dropbear-bitterling.ts.net`. AGH then serves DoH at `https://mini.dropbear-bitterling.ts.net/dns-query`, which can *replace* NextDNS as the single global DoH nameserver. Adds cert-renewal (~90 day) upkeep and still dies if the mini is down — hence not chosen.

**Reference — mini's tailnet identity:** IP `100.117.214.99`, MagicDNS name `mini.dropbear-bitterling.ts.net`. AGH already listens on all interfaces (`bind_hosts: 0.0.0.0`; `dig @100.117.214.99 doubleclick.net` → `0.0.0.0`), so it's *reachable* over the tailnet — the design simply chooses not to point Tailscale's DNS at it.

**Note on the AGH web UI:** the DNS settings page fields (Upstream / Bootstrap / Fallback / Private reverse DNS servers, EDNS, DNSSEC) are all *outbound*/validation settings, **not** the listen interface. `bind_hosts` (what AGH listens on) lives only in the install wizard and `/Applications/AdGuardHome/AdGuardHome.yaml`.

### Age encryption setup (one-time, mini only)

Push-button rebuild requires the AGH config seed to live in git, encrypted with `age` so the public dotfiles repo doesn't expose secrets.

```bash
# 1. Generate keypair (only needed once for your identity, ever)
mkdir -p ~/.config/age && chmod 700 ~/.config/age
age-keygen -o ~/.config/age/key.txt
chmod 600 ~/.config/age/key.txt

# 2. Capture the public key
grep '^# public key:' ~/.config/age/key.txt
#   → "# public key: age1xxxx...zzzz"

# 3. Push the private key to 1Password as the source of truth
op item create --category="Secure Note" --title="Age Encryption Key" \
  --vault=Personal "credential[concealed]=$(cat ~/.config/age/key.txt)"

# 4. Verify the 1Password backup matches local exactly
diff ~/.config/age/key.txt <(op read 'op://Personal/Age Encryption Key/credential') \
  && echo "✓ 1Password backup verified"

# 5. Wire chezmoi to the recipient.
#    `chezmoi init` prompts for the public key on the first run per machine
#    and caches the answer in `[data].age_recipient` of
#    ~/.config/chezmoi/chezmoi.toml, so subsequent inits don't re-prompt.
#    (No need to touch the local key file — `dot_config/private_age/private_key.txt.tmpl`
#    has been chezmoi-managing it via 1Password since the encryption was set up.)

# 6. Round-trip test
echo hello | chezmoi encrypt | chezmoi decrypt
#   → "hello" if the round-trip works
```

### Snapshot the live AGH config to the encrypted seed

After completing the AGH first-run wizard (or after any config change you want preserved):

```bash
# Copy the live config (root:wheel mode 600) to a user-readable temp,
# then let chezmoi add+encrypt it as a managed source file.
mkdir -p ~/.local/share/adguardhome-seed
sudo cat /Applications/AdGuardHome/AdGuardHome.yaml > ~/.local/share/adguardhome-seed/AdGuardHome.yaml
chmod 600 ~/.local/share/adguardhome-seed/AdGuardHome.yaml

chezmoi add --encrypt ~/.local/share/adguardhome-seed/AdGuardHome.yaml
# → creates dot_local/share/adguardhome-seed/encrypted_private_AdGuardHome.yaml.age in source

dots git add dot_local/share/adguardhome-seed/
dots git commit -m "chore: snapshot AGH config seed"
dots git push
```

### Fresh-machine rebuild flow

```
1. Bootstrap dotfiles (curl install.sh)
2. chezmoi init  → prompts; one prompt fetches the age key from 1Password
3. chezmoi apply → installs age, decrypts seed, runs scripts 02-04:
                   - 02: installs AGH, copies seed to /Applications, restarts service
                   - 03: pmset always-on
                   - 04: AGH is already answering (because seeded), DNS flips to 127.0.0.1
4. Manual one-off:
   - Router DHCP: set Static DNS 1 → 192.168.1.185 (one click in Linksys UI)
   - iCloud Private Relay off (if reusing same Apple ID, already off)
   - Browser DoH off (per browser, per profile)
```

## Mac Mini Shoko + Jellyfin Anime

The anime stack — **Shoko Server** (Docker/Colima) → **Shokofin** plugin → **Jellyfin** —
and its full setup runbook (GUI *and* API procedures, the franchise-grouping setting, and
the gotchas that bite) live in **[`docs/shoko-jellyfin.md`](docs/shoko-jellyfin.md)**.

Chezmoi automates the infra only: `run_after_05` (Colima VM + Easystore mount),
`run_after_07` (Shoko container), `run_after_08` (Jellyfin keep-alive). The
Shoko/Shokofin/library configuration is stateful UI+DB setup and is documented in that
file rather than codified.

## Mac Mini Reboot & Service Recovery

Rebooting the mini is safe and self-healing, but the recovery path splits by launchd type
— worth knowing before deciding whether a reboot is acceptable.

| Service | Mechanism | Comes back… |
|---|---|---|
| **AdGuard Home** | `/Library/LaunchDaemons/AdGuardHome.plist` (**Daemon**) | At boot, *before* login. LAN DNS outage is only the boot window. |
| **Colima** (→ Shoko, hbbs/hbbr) | `~/Library/LaunchAgents/com.rishi.colima.plist` (**Agent**) | Only on **login** |
| **Jellyfin keep-alive** | `~/Library/LaunchAgents/com.rishi.jellyfin.plist` (**Agent**) | Only on **login** |
| **Showtime Finder** | `~/Library/LaunchAgents/com.rishi.moviefinder.plist` (**Agent**) | Only on **login** |

**The Agents depend on auto-login.** `defaults read /Library/Preferences/com.apple.loginwindow autoLoginUser`
must return `rishi` — it does today. If auto-login is ever turned off (FileVault being the
usual cause, since it forces a pre-boot unlock), everything except AGH stays down after an
unattended reboot. Colima additionally needs `/Volumes/Easystore` mounted or its read-only
media mount fails.

**Batch reboot-requiring work.** System extensions (`macfuse`, Tailscale) only activate or
finish uninstalling on reboot — `systemextensionsctl list` showing `[terminated waiting to
uninstall on reboot]` means a reboot is pending. Install those before rebooting so one
restart covers them; each reboot costs a whole-house DNS blip.

**Post-reboot verification:**
```bash
tailscale status && tailscale serve status   # expect 3 mappings: /showtime, :8111, :8443
systemextensionsctl list | grep -i tailscale # expect ONE [activated enabled], no stale entries
colima status && docker ps                   # expect shoko (healthy), hbbs, hbbr
for p in 8096 8111 5151 3000; do curl -s -o /dev/null -w "$p: %{http_code}\n" --max-time 5 "http://127.0.0.1:$p/"; done
dig +short @127.0.0.1 doubleclick.net        # 0.0.0.0 = AGH filtering
ipconfig getifaddr en0                       # 192.168.1.185 = DHCP reservation held
```

**False alarm: Showtime (5151) reads DOWN right after boot.** The `bun` process under
`com.rishi.moviefinder.plist` binds the port before it can serve, so `curl` returns
`HTTP 000` for a few seconds while `lsof -nP -iTCP:5151 -sTCP:LISTEN` already shows it
listening. Re-test before concluding it failed. (It binds `*:5151` on IPv6 but answers
IPv4, IPv6, and `localhost` alike once ready.)

**Tailscale after a version change may need one GUI click.** If `tailscale status` says
`Tailscale is stopped` or the CLI errors with `Tailscale.CLIError error 1`, relaunching
via `open -a Tailscale` is often not enough — the menu-bar app wants a Connect / extension
permission confirmation. A reboot that clears stale extensions has resolved this; otherwise
click it at the machine.
