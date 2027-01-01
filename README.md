# Fractured Space Offline

Play **Fractured Space** again on Windows and Linux: offline against bots, in co-op with friends, or online on the community servers. One launcher does it all.

![Fractured Space Offline launcher](docs/images/launcher.png)

| Mode | What you get | Account |
|---|---|---|
| **Solo vs AI** | Conquest, Frontline, Legacy Episodes and the Charon, Christmas and Nebula Storm events, fully offline | None |
| **Online** | The community servers run by the Fractured Space community | Discord |
| **Host / Join co-op** | Your own match with up to four friends over LAN or VPN (experimental) | None |

Offline modes use a local server that emulates the official backend service (Fireline), which was shut down in 2019.

**[Download the latest release](https://github.com/kroryan/fractured-space-offline/releases/latest)**. Everything needed is in this repository; the installers do not download anything.

## Windows

1. Install **Fractured Space** from Steam (free; it is still available in Steam libraries).
2. Download **`FracturedSpaceOfflineSetup.exe`** from [Releases](https://github.com/kroryan/fractured-space-offline/releases/latest).
3. Run it. Check that the game folder is correct (usually `...\steamapps\common\Space`; click *Browse* if it was not detected) and click **Install**.
4. Open **Fractured Space Bootstrapper Offline** from the Start menu or the desktop.
5. In game: **Battle → Solo**, then **Solo vs AI**, **Frontline** or **Legacy Episodes** (including Charon, Christmas, Nebula Storm, Conquest 3v3 and the original tutorial).

The installer:
- Applies the client patch to the game. The files are embedded in the installer (the `patch/` folder of this repository) and checked by SHA-256. The original files are backed up to `<game>\fractured-offline-backup`.
- Installs the launcher to `%LOCALAPPDATA%\Programs\fractured-space-bootstrapper-offline`.
- Creates shortcuts and an entry in *Settings → Apps* to uninstall it. When uninstalling, you can choose whether to restore the original game files.
- Tells Windows not to upscale the game on high-DPI screens.

Offline play works without a connection, and the installer needs no administrator rights. It does not install certificates or modify the `hosts` file.

Windows SmartScreen may warn about the installer because it is not code-signed. Click *More info → Run anyway*.

The installer, launcher, F1 menu and project documentation are English-only, regardless of the system language.

## Linux

Install **Fractured Space** and a Proton version from Steam first. Native, Flatpak and Snap Steam are supported, including extra library folders. Then pick one download from [Releases](https://github.com/kroryan/fractured-space-offline/releases/latest):

| File | For | Install |
|---|---|---|
| `fractured-space-offline_<version>_all.deb` | Debian, Ubuntu, Pop!_OS, Mint | Double-click it, or `sudo apt install ./fractured-space-offline_*_all.deb` |
| `fractured-space-offline-<version>-linux.tar.gz` | Steam Deck, Arch, Fedora and others | Extract it and run `./install.sh` (current user only, no root) |
| `FracturedSpaceOffline-x86_64.AppImage` | Running without installing | `chmod +x` it and run it |

Open **Fractured Space Offline** from the applications menu. It finds the game and its Proton prefix (`compatdata/310380`); use *Browse* if the game is somewhere else. Click **Install** once, then **Play**.

- **Extra paks** turns event maps and mods on or off; *Safe mode* starts without any of them.
- **Setup** selects the Proton version and can restore the original game files.
- The window needs GTK 3 and PyGObject (installed by the `.deb`, present on SteamOS and most desktops). Without them the launcher falls back to zenity or kdialog dialogs.

Command line: `--solo`, `--online`, `--host`, `--join IP`, `--safe-mode`, `--patch-only`, `--restore`, `--server-only`.

Overrides: `FSO_GAME_DIR`, `FSO_PROTON`, `FSO_PORT`, and `FSO_USE_RUNTIME=0` to bypass the Steam Linux Runtime container. Logs are in `~/.local/share/fractured-space-offline`: `requests.log` and `logs/last-launch.log`.

## Online play

![Online mode](docs/images/launcher-online.png)

1. Choose **Online** and click **Sign in with Discord**. Your browser opens; let it open the launcher when it asks.
2. Click **Play**. In game, go to **Battle → Online**.

Matches are arranged on the [community Discord](https://lifeline.returnvector.net/discord.html). If the browser cannot open the launcher, use **Enter code**.

- The backend at `lifeline.returnvector.net` and the sign-in service are run by the community, not by this project. They come from [Tigerhacker's Fractured Space Bootstrapper](https://github.com/Tigerhacker/fractured-bootstrapper).
- Signing in shares your basic Discord profile (name, ID and avatar) with that server. The sign-in is stored for your user only (encrypted on Windows) and is never used in offline modes. **Sign out** deletes it.
- The F1 menu and trainer are never loaded online. Offline progress and statistics stay separate from your online account.

## Extra paks

![Extra paks](docs/images/launcher-paks.png)

Event maps and mods live in `spacegame/Content/BootstrapperPaks`. Turn each one on or off, or use *Safe mode* to start without any of them.

## How it works

```
FracturedSpaceBootstrapperOffline.exe
 ├─ local HTTP server on a free 127.0.0.1 port   ← recorded api.fireteam.net responses
 ├─ sets windowed fullscreen at the screen's native resolution
 └─ starts "Fractured Space.exe" -flhost=http://127.0.0.1:<port> -discord=offline
```

- The game needs the **Fireline** service to log in and to load the account, ships and progression.
- The patched game executable accepts `-flhost` to use a different server.
- The launcher contains a minimal emulator that serves recorded responses from the original service, based on [Tigerhacker/refireline](https://github.com/Tigerhacker/refireline).
- Requests made by the game are logged to `requests.log` in the install folder. Requests without a recorded response are marked `MISS`.

### Co-op status

The launcher includes an experimental co-op admission flow. A host must allow inbound **TCP 8090** for join requests and **UDP 7777** for game traffic; the launcher binds these services to the selected local address. The host explicitly accepts each new guest. Accepted guest identities are saved locally and reused on later joins.

For Internet play, use a private VPN such as **Tailscale** (recommended) or ZeroTier so both players are on the same virtual LAN; this avoids exposing ports on a public router. On a direct Internet connection, forward TCP 8090 and UDP 7777 to the host PC. Do not expose other management ports.

The host can choose a party size of two to four humans and how many humans belong on the host's team. Approved guests are assigned to fill those team sizes, and the wrapper passes the selected team in the Unreal join URL. Team placement and bot rebalancing still depend on undocumented game behavior; a two-live-client team-assignment session has not been confirmed.

### Personal profiles and F1 menu

Each installation creates its own player identity. New profiles keep all ships unlocked and the recorded experience for level 68, with inherited combat statistics cleared. Supported statistic updates are saved under `profiles/<player-id>.json` in `%LOCALAPPDATA%/FracturedSpaceOffline`, or the Linux state directory. Live result events are saved locally and imported with duplicate protection. A full in-game match completion still needs validation.

On Windows, **F1** opens a menu rendered inside the game using DirectX 11. It includes personal profile controls and local-server trainer actions adapted from [Makichika's trainer](https://github.com/Makichika/Fractured-space-cheat-menu). Start a local match and wait for your ship to spawn before using combat controls. Co-op guests cannot modify the host server. Profile changes refresh on the next login. Combat controls and in-game rendering still need gameplay validation; runtime testing was blocked by tool approval review.

### Limitations
- Inventory and unlocks come from a recorded account. Personal combat history starts empty; supported profile updates are saved per player.
- The store and purchases do not work.
- The launcher can share a game folder with the [Fractured Space Bootstrapper](https://github.com/Tigerhacker/fractured-bootstrapper), but each one reapplies its own patch. This launcher has its own app directory and marker, and reuses the shared game patch when its hashes match. If a different Bootstrapper patch is present, the installer stops instead of overwriting it.

## Repository layout

| Path | Contents |
|---|---|
| `src/Launcher/OfflineLauncher.cs` | Launcher with the built-in local Fireline server |
| `src/Launcher/CoopAdmission.cs`, `src/Launcher/UdpRelay.cs` | Experimental approved guest admission and UDP forwarding |
| `src/ServerWrapper/ServerWrapper.cs` | Wrapper for the game's dedicated server process |
| `src/Launcher/README.txt` | Readme installed next to the launcher |
| `src/Installer/Installer.cs` | Graphical installer/uninstaller (applies the patch and installs the launcher) |
| `server/responses.json` | Recorded `api.fireteam.net` responses (from refireline) |
| `server/fireline_emu.py` | Alternative Python/Flask version of the server |
| `patch/` | Client patch files (modified game executable, `BP.pak` and UI scripts) |
| `src/Launcher/LauncherWindow.cs`, `ExtraPaks.cs`, `SteamPresence.cs`, `OnlineAccount.cs` | Windows launcher window, extra paks, Steam "now playing", online sign-in |
| `linux/fso_linux.py` | Linux launcher: Steam/Proton detection, patching, local server |
| `linux/launcher_gtk.py`, `linux/bootstrapper_paks.py`, `linux/online_account.py` | Linux launcher window, extra paks and online sign-in |
| `linux/build_packages.py` | Builds the `.deb`, `.tar.gz` and AppImage |
| `linux/AppRun`, `linux/*.desktop` | AppImage entry point and desktop entry |
| `linux/mksquashfs.py` | Minimal SquashFS writer, so the AppImage can be built on any OS |
| `linux/build_appimage.py` | AppImage build script |
| `linux/runtime-x86_64` | AppImage type2 runtime (from AppImage/type2-runtime, release 20251108) |
| `assets/app.ico` | Application icon |
| `build.ps1` | Build script for Windows |
| `build.sh` | Builds every release file, including the Windows installer, on Linux |

## Building

Windows builds need the .NET Framework C# compiler and Visual Studio Build Tools with the Desktop development with C++ workload for the DirectX 11 F1 overlay.

```powershell
powershell -ExecutionPolicy Bypass -File build.ps1
```

This produces:
- `dist\FracturedSpaceOfflineSetup.exe`: the Windows installer, a single file that contains the launcher, the data and the patch.
- `dist\FracturedSpaceOffline-x86_64.AppImage`: the Linux build (needs Python 3 on the build machine).

On Linux, `build.sh` builds every release file, including the Windows installer, with portable tools kept in `obj/tools`:

```bash
./build.sh --fetch-tools   # once
./build.sh
```

Tests: `python3 -m unittest discover -s tests` and `node tests/gamemodes-offline.test.js`.

### Python server (optional)

```bash
pip install flask
python server/fireline_emu.py        # http://127.0.0.1:8080
```

Then start the patched game:

```bat
set SteamAppId=310380
"...\Space\spacegame\Binaries\Win64\Fractured Space.exe" -flhost=http://127.0.0.1:8080 -discord=offline
```

## Community client updates

Both platforms integrate the published [Tigerhacker Bootstrapper v2.1.2](https://github.com/Tigerhacker/fractured-bootstrapper/releases/tag/v2.1.2) client and server patch, alongside retained [Makichika client fixes](https://github.com/Makichika/Fractured-space-fixe-). The patched game and its local server load every `.pak` in `spacegame/Content/BootstrapperPaks`, where the event maps are installed; the stock game ignores that folder. Discord avatars retain their offline fallback. See [the update review](docs/bootstrapper-updates.md), `tools/bootstrapper-lock.json` and `tools/makichika-lock.json` for provenance and limits.

## Credits and license

### The Expanse ship sources under review

**Secondary project, currently parked:** Expanse integration remains on the separate `expanse` branch. The normal `main` binaries do not include its ships or catalog. Installing the normal version directly disables a remaining test-fleet PAK, preserving a recovery copy and your player profiles.

The downloaded SpaceEngine sources have been inventoried, including ship definitions inside their ZIP-based PAKs. Each of the seven reviewed packages contains one ship; these ships are not yet integrated or included in the installer. The [full source review](mods/expanse/README.md) records attribution, license links, technical blockers and the required default-account ownership behavior once playable assets exist. No third-party graphics or sounds are redistributed by this review.

| Ship | Model / texture credit | SpaceEngine adaptation | Declared graphics license |
| --- | --- | --- | --- |
| [MCRN Tachi (planned in-game name: Rocinante)](https://steamcommunity.com/sharedfiles/filedetails/?id=2211361535) | Anton Perfilev (`wintermute666`) | jamesmule | CC BY-NC-SA 4.0 |
| [Razorback](https://steamcommunity.com/sharedfiles/filedetails/?id=2224316655) | Chris Kuhn; CC0Textures.com | jamesmule; retro-visor | CC0 1.0 |
| [MCRN Donnager](https://steamcommunity.com/sharedfiles/filedetails/?id=2375119898) | Chris Kuhn; distributed by strawfinch | jamesmule; retro-visor | CC0 1.0 |
| [UNN Mayotte](https://steamcommunity.com/sharedfiles/filedetails/?id=2687045417) | Azzecco (`lux_comodo`) | jamesmule | CC BY-NC 4.0 |
| [MCRN Avalanche](https://steamcommunity.com/sharedfiles/filedetails/?id=2687094193) | Azzecco (`lux_comodo`) | jamesmule | CC BY-NC 4.0 |
| [Epstein's Yacht](https://steamcommunity.com/sharedfiles/filedetails/?id=2368610280) | Chris Kun as credited by the source; strawfinch / owlstraw | retro-visor | Conflicting CC0 / CC BY notices; mod-specific texture rights need clarification |
| [MCRN Chariot-Type Dropship](https://steamcommunity.com/sharedfiles/filedetails/?id=2375181309) | Chris Kuhn; distributed by strawfinch | jamesmule | CC0 1.0 |

The [fleet integration plan](mods/expanse/INTEGRATION_PLAN.md) defines the proposed roles, weapon/effect work, balance checks and ownership requirements. It is a plan, not a claim of implemented ships.

The project's code license does not replace third-party graphics licenses. Source-derived television audio is excluded from any proposed import unless separately licensed. These credits do not imply endorsement.

- [Makichika/Fractured-space-fixe-](https://github.com/Makichika/Fractured-space-fixe-): community client fixes and assets.
- [Tigerhacker/refireline](https://github.com/Tigerhacker/refireline): Fireline emulator and recorded responses (GPL-3.0).
- [Tigerhacker/fractured-bootstrapper](https://github.com/Tigerhacker/fractured-bootstrapper): origin of the client patch included in `patch/`.
- [AppImage/type2-runtime](https://github.com/AppImage/type2-runtime): AppImage runtime (MIT).
- This project is licensed under **GPL-3.0** (see `LICENSE`).

Fractured Space is the property of its respective owners. This project is not affiliated with them. The `patch/` folder contains community-modified client files, included only to preserve the game.
