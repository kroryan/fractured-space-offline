# Changelog

## 1.7.1 — Discord sign-in on COSMIC and other Linux desktops

- Fixed Discord sign-in never returning to the launcher on desktops other than GNOME and KDE. Their `xdg-open` ignored the link handler because its program path was quoted, and gave the link back to the browser.
- The launcher now says so when it rejects a sign-in link instead of ignoring it silently.

## 1.7.0 — Online play on the community servers

- Added an Online mode on Windows and Linux. It signs in with Discord through the community backend (`lifeline.returnvector.net`) like the Fractured Space Bootstrapper, checks the sign-in before each launch and starts the game against that backend.
- Sign-in links are accepted only after starting a sign-in from the launcher, so a web page cannot switch the account. The sign-in is stored for the current user only, encrypted on Windows, and can be removed with Sign out.
- The F1 menu, trainer, local server and match recorder are not loaded in online sessions. Offline sessions never contact the backend.
- Added screenshots and an overview of the modes to the README.

### Verification limits

- The sign-in link, storage, rejection of an invalid sign-in by the real backend and the launch arguments were tested. Signing in with a real Discord account and playing an online match were not.

## 1.6.0 — Bootstrapper 2.1.2, new launcher and Linux packages

- Integrated the published Tigerhacker/fractured-bootstrapper v2.1.2 patch: the `BootstrapperPaks` folder in the client and `spserver.exe`, the restored Charon and Christmas event maps, new Legacy Episodes (Charon, Christmas, Nebula Storm, Conquest 3v3 and the original tutorial), and the Nebula Storm stripes on the minimap. Offline statistics hooks, server ordering and the drafting UI are preserved.
- Added the 23 crew members missing from the owned-crew list. Crew experience is only added for crew without a local value.
- The patched dedicated server is installed behind the co-op wrapper as `spserver_original.exe`. The trainer's guarded functions are unchanged in it.
- New launcher window on Windows and Linux with play modes, co-op options, an extra paks list and safe mode. Artwork and fonts are read from the installed game.
- Linux: added a `.deb` and a `.tar.gz` with a per-user installer, one-click setup with game and Proton prefix detection, Proton selection, and restoring the original game files. `build.sh` builds every release file on Linux, including the Windows installer.
- Windows: Steam shows the game as running while it is open.
- Fixed account requests made under a personal identity. Licenses, player info, medals, status and crew progress were only recorded under the original account ids and returned nothing, which left the account without credits and the Crew page disabled.
- Fixed the co-op host never reporting a ready server: the wrapper waited for a log line the real server does not print.
- Fixed uninstalling on Windows after installing twice, which left the offline marker in the game folder.
- `Makichika_CharonEvent_P.pak` and `Makichika_XmasEvent_P.pak` are replaced by upstream's corrected `Event_*.pak` and retired with recovery copies.

### Verification limits

- Checked on Linux with Flatpak Steam and Proton 11: patching, login and hangar in the real client; the solo lobby, and the Charon, Christmas, Nebula Storm and co-op matches starting on the dedicated server. A complete match was not played.
- The Windows installer, launcher window, local server and uninstaller were run through Proton, not on Windows. Steam presence and the F1 menu built with LLVM-MinGW have not been run.
- Co-op with two live game clients remains unconfirmed.

### Deferred

- Makichika/Fractured-space-fixe- `a11f84a`: its client executable is based on Bootstrapper V2 and predates the `BootstrapperPaks` loader in v2.1.2. Its other game files are already included.
- Upstream's Discord landing page, updater and online launcher changes do not apply to the offline launcher.

## 1.5.0 — Bootstrapper 2.0.1 offline integration

- Integrated the published Tigerhacker/fractured-bootstrapper v2.0.1 client patch (upstream patch level 34), including the firing-range null lobby-interface guard, destroyed-missile warning cleanup, drafting player-cache refresh, minimap jamming display, Protector shield-field visuals and Venturer skin bindings. Kept the offline launcher, local identities, F1 trainer and personal match statistics.
- Added Solo vs AI Frontline and the revised Solo/Legacy layouts. Integrated the published license and bundle responses for missing entitlements without replacing account progression, crew XP or statistics. Imported the upstream BaseEngine network configuration.
- Added a per-launch nonce check so the Online tile is disabled only while this offline session is live. A stale flag after a crash cannot disable a later online launch. The local backend now chooses a free port by default.
- Adapted Steam Linux Runtime container selection, Flatpak Steam client-library HOME handling, case-insensitive path resolution, AppImage environment cleanup and Proton wait-for-exit behavior. Linux launch output is retained in logs/last-launch.log. Linux runtime behavior is covered by fixture tests; it has not been executed on a Linux host for this release.
- Retired the three superseded Makichika overlay PAKs, retaining recovery copies when upgrading. The normal installer also disables a remaining Expanse test PAK. Added executable verification with repair instructions for restored/unpatched game files and preserved original backup markers on repeated updates.
- Main remains the normal fleet edition; Expanse is a separate, paused secondary branch and is not included in these binaries. The source audit below is historical, not a release announcement for imported ships.

## Unreleased — The Expanse source audit

- Expanded the current inventory to seven ships with the Chariot-Type Dropship, and added a proposed integration/balance plan. The Tachi asset is planned to appear as Rocinante with its source model unchanged.

- Inventoried all six downloaded SpaceEngine packages, including archived definitions: one ship and one SM02 mesh per package, with source paths, sizes and SHA-256 hashes.
- Added model/texture and SpaceEngine adaptation credits to README.md, linked the declared per-asset licenses, and recorded the yacht's conflicting license notices.
- Added a repeatable source audit script. Playable integration and default-account ownership remain pending compatible Unreal 4.19.2 assets and client/server registration; no new ship assets or installer binaries are published by this audit.

## 1.4.1 — English-only interfaces and documentation

- Removed automatic Spanish localization and translated strings from the installer, launcher and DirectX 11 F1 menu. All application-owned text now uses English regardless of the Windows display language.
- Translated the trainer security documentation into English and recorded the English-only policy in project rules.
- Rebuilt the Windows installer and Linux AppImage. This release retains the personal profiles and F1 trainer features from 1.4.0, including its documented gameplay verification limits.

## 1.4.0 — Personal profiles and in-game F1 menu

- Adapted the Dreadnought launcher dark palette and DirectX 11 F1 overlay to Fractured Space.
- Embedded the Makichika solo trainer engine behind an authenticated loopback bridge, with player/allied/enemy invulnerability and allied/enemy ship spawning exposed inside the game. The trainer uses the configured original server path and retains upstream signature checks. Guests cannot operate the host trainer.
- Added profile controls for credits, level 68 and resetting personal statistics. The default inventory keeps all ships unlocked.
- Removed inherited combat history from new Windows and Linux profiles, including account, mode, ship and combo statistics. Added per-identity persistence for supported PUT/PATCH updates and live result event recording, with match-ID duplicate protection, without changing recorded inventory/experience.
- Added trainer revision/hashes and update rules, and retained overlay third-party licenses.

### Verification limits

- Profile reset, persistence and identity isolation were verified locally. The trainer and overlay compile; runtime trainer tests were blocked by automatic tool review, so combat actions and F1 rendering in the actual game remain unverified.
- Live engine result events are recorded locally and imported into the personal profile. Aggregation and duplicate protection were tested with representative events; real match completion still needs gameplay validation. Only explicitly reported statistics are accumulated.
- The native in-game F1 overlay is currently Windows-only; the AppImage includes the personal statistics backend.

## 1.3.0 — Community client fixes

- Bundled all 14 game-side files from Makichika/Fractured-space-fixe- at `7e43fb70ca660c35ae903fcc1f703b9c0a624cb0` in the Windows installer and Linux AppImage, with SHA-256 verification.
- Updated the patched client executable, draft UI, scoreboard/player scripts, map jamming, Venturer skins and Protector shield visuals; included Charon and Christmas event client content and Discord avatar client support.
- Preserved the offline launcher, local backend, co-op wrapper and existing offline UI patches.
- Added a reproducible update script and revision/hash lock for future imports. Bootstrapper application files are not installed over the user's online Bootstrapper.

### Compatibility limits

- Charon/Christmas modes and game-time effect clocks require compatible server behavior. Client content alone does not add the reference author's private server fixes.
- Discord profile avatars require the reference Bootstrapper's local avatar service; offline play retains the client's fallback avatars.
- Automated checks cover packaging, backend identity, co-op admission and server startup. Full visual gameplay and two-live-client team assignment require a play session.

## 1.2.0 — Co-op team distribution

- Added host controls for two to four human players and the number of humans on the host's team, covering all requested splits including 1–1, 1–2, 2–1, 1–3, 2–2 and 3–1.
- Added per-guest team assignment during host approval, persistent guest team identities, and capacity enforcement in the Windows launcher and Linux AppImage.
- Passed each assigned team through the dedicated-server wrapper as a `Team` Unreal URL option and included the selected team sizes in the host map URL.
- Isolated offline installation state from the online Bootstrapper marker; the installer now stops instead of replacing a different Bootstrapper patch in the shared game folder.
- Updated the launcher and wrapper version to 1.2.0.

### Verification limits

- Team sizes, admission assignments and wrapper URL options are covered by local smoke checks; the game server may override requested teams and still needs a two-live-client confirmation.
- Bot balancing remains controlled by the game's undocumented server behavior.

## 1.1.0 — Co-op preview

- Added a Windows launcher mode screen for solo, hosting and joining, with the last selection remembered.
- Added local interface selection, prioritizing adapters whose names identify Tailscale, ZeroTier, Hamachi or Radmin.
- Added Windows launch progress and Linux desktop mode selection/progress dialogs.
- Added host join approval over TCP 8090, saved guest identities, and an approved-peer UDP 7777 relay.
- Added a dedicated-server wrapper that preserves the original `spserver.exe`; included it in the Windows installer and AppImage payload.
- Added the co-op Conquest game mode to the host wrapper; a headless server smoke test confirms the mode loads, enters `InProgress` and listens on UDP 7777.
- Added identity rewriting to the local Fireline response emulator and documented VPN/port setup.
- Rewrites player identity claims in the recorded access token and compressed refresh token in both launchers.

### Known limitations

- The co-op path is an experimental preview and has not been validated with two live game clients.
- Automatic team placement and bot rebalancing are not confirmed; the game server behavior is undocumented.
- Internet play is best-effort and depends on the host network/VPN allowing TCP 8090 and UDP 7777.
