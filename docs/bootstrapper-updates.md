# Bootstrapper 2.1.2 offline integration

The reviewed source is `Tigerhacker/fractured-bootstrapper` at
`d37135a`, release **v2.1.2**, upstream patch level **35**.
`tools/bootstrapper-lock.json` records the published ZIP digest and each
imported file digest. This project uses patch level **36**.

| Area | Integration |
| --- | --- |
| Client and server executables | Published files. Both mount `spacegame/Content/BootstrapperPaks`; `-NoBootstrapperPaks` skips it in the client. |
| `spserver.exe` | Installed as `spserver_original.exe`, because the co-op wrapper holds the `spserver.exe` name. Only five bytes of existing code differ from stock (the pak-folder hook), so the trainer's guards still match. |
| Event paks | `Event_Charon.pak` and `Event_Christmas.pak` in `BootstrapperPaks`, the only folder the patch may create. A pak the player disabled stays disabled when patching again. |
| Launch state | `bootstrapper-launch.json` also lists the installed event episodes, so the Legacy page never offers a missing map. |
| Entitlements | Licenses, bundle check and owned crew. Crew XP is added only for crew without a local value. Upstream now stores decoded JSON; the sync script converts it to the recorded string format. |
| Preserved local behavior | Result recording in `results-script.js`, server ordering in `startgame-script.js`, the drafting UI including its Eye Assault entry, identities, statistics, co-op admission and the F1 trainer. |
| Steam presence | Windows launcher, in process; Proton already registers the game on Linux. |
| Online mode (1.7.0) | Discord sign-in, `bearercheck` validation with upstream patch level 35, and the community backend URL. The trainer, F1 menu, local server and recorder stay off. |
| Excluded | Discord avatars, Electron UI, auto-updater. |

Retired paks: the three visual overlays now in `BP.pak`, and Makichika's two
event paks. The latter contain the same 22 files each as `Event_*.pak` without
upstream's load fixes, and their `_P` suffix would override them.

## Repeating the update

1. Fetch `obj/reference-bootstrapper` and compare commits, manifests, patch
   descriptions and published release notes against the lock. Do not infer
   that every testing patch ships, or that the tag's checked-in data is complete.
2. Download the published manual-patch ZIP. Run
   `python tools/sync_bootstrapper.py --zip <zip> --release <tag> --revision <sha>`
   to review; add `--apply` only after compatibility review. It verifies every
   ZIP entry against SHA256SUMS and updates both platform manifests. Review
   every preserved local adaptation against the corresponding new upstream file.
3. If entitlements changed, extract only `resources/data/fireline-responses.json`
   from the official package and review it. Run
   `python tools/sync_bootstrapper_entitlements.py --source <file> --release <tag> --apply`.
   Do not import captured statistics, crew XP or player progression.
4. Review retired overlays and update migration code alongside both manifests.
   Bump this project's version/patch level, changelog and notices. Build with
   `powershell -ExecutionPolicy Bypass -File build.ps1`.
5. Run the Python tests, `node tests/gamemodes-offline.test.js`, relevant C#
   smoke tests and `tests/Smoke-UpstreamRuntime.ps1`. The native test copies
   mutable files into an isolated workspace stage and never patches the game
   installation. Review failures before publishing.

Automated checks cover payload hashes, executable patch bytes, UI state,
entitlement routes, identity/profile isolation and Proton command construction.
They do not establish balance, every mode's end-to-end behavior or runtime
compatibility on every Linux distribution. Keep those limits explicit.
