#!/usr/bin/env python3
"""Fractured Space Offline - Linux launcher (offline, co-op and community servers).

- Finds the Fractured Space install in your Steam libraries
- Applies the client patch (from ../patch, verified by SHA-256; originals backed up)
- Finds a Proton installation to run the game with
- Runs a local Fireline emulator on a free localhost port (recorded responses)
- Starts the game in windowed fullscreen and stops the server when it exits

Only needs Python 3.7+ (standard library). The launcher window uses GTK 3 when
PyGObject is installed; zenity/kdialog dialogs are the fallback.

Options:
  --solo | --online | --host | --join IP   skip the launcher window
  --safe-mode                   start without any extra paks
  --restore                     put the original game files back
  --server-only                 run only the local server

Environment overrides:
  FSO_GAME_DIR   path to the game folder (.../steamapps/common/Space)
  FSO_PROTON     path to a Proton folder or its 'proton' script
  FSO_PORT       local server port (default: choose a free port)
  FSO_USE_RUNTIME  set to 0 to bypass the Steam Linux Runtime container
"""
import argparse
import atexit
import fcntl
import glob
import uuid
import base64
import hashlib
import http.server
import ipaddress
import json
import os
import re
import shutil
import signal
import socket
import socketserver
import subprocess
import sys
import threading
import time
import zlib

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from profile_store import ProfileStore, MatchRecorder
from proton_support import case_path, launch_command
import bootstrapper_paks
import online_account

APP = "Fractured Space Offline"
APPID = "310380"
HERE = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.environ.get("FSO_DATA_DIR", HERE)
PATCH_DIR = os.path.join(DATA_DIR, "patch")
RESPONSES = os.path.join(DATA_DIR, "responses.json")
STATE_DIR = os.path.join(os.environ.get("XDG_DATA_HOME", os.path.expanduser("~/.local/share")),
                         "fractured-space-offline")
LOG = os.path.join(STATE_DIR, "requests.log")
PORT = int(os.environ.get("FSO_PORT", "0"))
LAUNCH_NONCE = uuid.uuid4().hex
PREFIX = "https://api.fireteam.net/"
RECORDED_IDENTITY = "197a97fc-4179-43f4-b009-9432ac0c8e53"
ACTIVE_IDENTITY = os.environ.get("FSO_PLAYER_ID", RECORDED_IDENTITY)
GAME_EXE_REL = "spacegame/Binaries/Win64/Fractured Space.exe"
BACKUP_DIR = "fractured-offline-backup"
SERVER_EXE_REL = "spacegame/Binaries/Win64/spserver.exe"
PATCH_LEVEL = 36
OFFLINE_MARKER = "fractured-space-offline.json"
SERVER_ORIGINAL = "spserver_original.exe"
WRAPPER_MAX_SIZE = 4 << 20  # the real server is over 50 MB; the wrapper is a few KB
SETTINGS = os.path.join(STATE_DIR, "settings.json")
# The only folders the patch may create. Any other missing folder means a broken install.
CREATE_DIRS = {"spacegame/Content/BootstrapperPaks"}
RETIRED_PAKS = (
    "Makichika_MapJamming_P.pak", "Makichika_ProtectorShield_P.pak", "Makichika_VenturerSkins_P.pak",
    "Makichika_CharonEvent_P.pak", "Makichika_XmasEvent_P.pak", "FSO_Expanse_Experimental_P.pak")

PATCH = [
    ("xmas-event.png", "spacegame/Content/UIResources/frontend/views/gamemodes/images/legacy/xmas-event.png", "d030283c97c009d8f1e1bf0db45cfa83c4840681a840ea45779309cc8644dcbf"),
    ("fog-event.png", "spacegame/Content/UIResources/frontend/views/gamemodes/images/legacy/fog-event.png", "4e05dc1edc0cc3fff0837ecd0f9582989488045e63be0e71a218432e7b04ae05"),
    ("charon-event.png", "spacegame/Content/UIResources/frontend/views/gamemodes/images/legacy/charon-event.png", "cb7d6efe2c0682342dde1b87170fdc3b8c397b6d5a132563e205884cca2de198"),
    ("Event_Christmas.pak", "spacegame/Content/BootstrapperPaks/Event_Christmas.pak", "7de663defe674082b45a782b3d0cc6df676cf6567d0a845ee756e4d9c2e5340a"),
    ("Event_Charon.pak", "spacegame/Content/BootstrapperPaks/Event_Charon.pak", "df58934b92ef8daa37e82e47e0b9563ba6546215d95d790ba809eef5462f5ee1"),
    ("spserver.exe", "spacegame/Binaries/Win64/spserver.exe", "0867f0d175a0ced06a25024a12efdd06cc5f80f72b00357e135b8c6c9febde73"),
    ("gamemodes-styles.css", "spacegame/Content/UIResources/frontend/views/gamemodes/gamemodes-styles.css", "745ef4828c7c7165b161105767f1baf8a4952f20de2da1ef359d3ecdb3630b73"),
    ("BaseEngine.ini", "Engine/Config/BaseEngine.ini", "047690ae6ce7ba5c0c7a5c8ab5b786050f02f985f3f8958f4d66f85ad1223dd4"),
    ("player.js", "spacegame/Content/UIResources/frontend/script/player.js", "8e722a3a5205808fc84cad489c0e9f0c70ccac96bdc43ba58006400429c8ffaa"),
    ("common.js", "spacegame/Content/UIResources/frontend/script/common.js", "42c777e308cbbbb147ad95c9ba84e116f696f8c9c98e800ee1f769a551b37d2c"),
    ("scoreboard.js", "spacegame/Content/UIResources/frontend/map/scoreboard.js", "91a4d1342dbee1786421eba7ab138126e599ef5819881ba512f7d77f3d39368b"),
    ("mode-selector.js", "spacegame/Content/UIResources/frontend/drafting/mode-selector.js", "9b83c60984b50c2ce82fd6690e808b10acc9332df076000781cc994b97d07be7"),
    ("drafting-style.css", "spacegame/Content/UIResources/frontend/drafting/drafting-style.css", "141794cd40ffbf06c30d3f05cdaea2be05fc6c60384143922b7dbf5dd6b45079"),
    ("drafting-script.js", "spacegame/Content/UIResources/frontend/drafting/drafting-script.js", "f0123b19191d9208581fd8a77dcd9c440af1d8f3cff1b6811dce16aafa5cfdb1"),
    ("Makichika_DiscordAvatars_P.pak", "spacegame/Content/Paks/Makichika_DiscordAvatars_P.pak", "9ef2d2f35d9ef8df8a0e26258992a6e018db5f47d50e2cef8bc012017812a23c"),
    ("Fractured Space.exe", "spacegame/Binaries/Win64/Fractured Space.exe", "db2250c7a29f7427215ac510ee9eb32c9d2bb89437eba8d9ef475e64ea7d4b01"),
    ("ClientConfig.json", "spacegame/ClientConfig.json", "0087a651ad5fbb235fa438b8d3a3f47cf2f6b11b3f88c528f82c48ccdc8d4b91"),
    ("startgame-script.js", "spacegame/Content/UIResources/frontend/views/startgame/startgame-script.js", "1c62a37d09fc3930aa97e7b798c337e95ce1d24be4829fa15e62eb23de7711af"),
    ("startgame-style.css", "spacegame/Content/UIResources/frontend/views/startgame/startgame-style.css", "49e856f3667e0c22db18a8c864c62ae66f1e1e2940d0efb783955ea6e0460301"),
    ("gamemodes-config.js", "spacegame/Content/UIResources/frontend/views/gamemodes/gamemodes-config.js", "780991ec9a9da6a8a747e13db68c6187e05a171fd2d0e67fd11f630f7bd54576"),
    ("nsloctext.js", "spacegame/Content/UIResources/frontend/data/translations/nsloctext.js", "0af5b738f6b2188c9ed82298ddc57b43cce30ce67eada31d305a21cf2e650684"),
    ("BP.pak", "spacegame/Content/Paks/BP.pak", "7247a7f93dd938f8e0b9113b8cd6d0384a45b5b4bf5909a6e4b491e79f3b9033"),
    ("results-script.js", "spacegame/Content/UIResources/frontend/views/results/results-script.js", "c3cf69101faccd85c84c54102a377fb16f8cd05ed18ea7ca2beef3d3303d4852"),
    ("hangar-script.js", "spacegame/Content/UIResources/frontend/views/hangar/hangar-script.js", "b3290327dfa2c94af87a58aa13b3021706f5685f249edbcd1a34bbb40ff8eede"),
]

log_lock = threading.Lock()


def rewrite_identity_payload(payload):
    if ACTIVE_IDENTITY == RECORDED_IDENTITY:
        return payload
    text = payload.decode("utf-8", "replace").replace(RECORDED_IDENTITY, ACTIVE_IDENTITY)

    def rewrite_jwt(match):
        try:
            part = match.group(1)
            part += "=" * ((4 - len(part) % 4) % 4)
            decoded = base64.urlsafe_b64decode(part.encode()).decode().replace(RECORDED_IDENTITY, ACTIVE_IDENTITY)
            return "eyJhbGciOiJIUzI1NiJ9." + base64.urlsafe_b64encode(decoded.encode()).decode().rstrip("=") + "."
        except Exception:
            return match.group(0)

    text = re.sub(r"eyJhbGciOiJIUzI1NiJ9\.([A-Za-z0-9_-]+)\.", rewrite_jwt, text)

    def rewrite_refresh(match):
        try:
            part = match.group(2) + "=" * ((4 - len(match.group(2)) % 4) % 4)
            raw = zlib.decompress(base64.urlsafe_b64decode(part.encode())).decode("utf-8")
            raw = raw.replace(RECORDED_IDENTITY, ACTIVE_IDENTITY)
            packed = base64.urlsafe_b64encode(zlib.compress(raw.encode("utf-8"))).decode().rstrip("=")
            return match.group(1) + "." + packed + "." + match.group(3) + match.group(4)
        except Exception:
            return match.group(0)

    text = re.sub(r"(\"refresh_token\"\s*:\s*\")\.([A-Za-z0-9_-]+)\.([A-Za-z0-9_-]+)(\")", rewrite_refresh, text)
    return text.encode("utf-8")


def log(msg):
    line = time.strftime("%H:%M:%S ") + msg
    print(line, flush=True)
    with log_lock:
        try:
            with open(LOG, "a", encoding="utf-8") as fh:
                fh.write(line + "\n")
        except OSError:
            pass


class LaunchError(Exception):
    """A problem the player has to act on; the message is shown as is."""


def fail(msg):
    raise LaunchError(msg)


def show_error(msg):
    """Show a dialog when started from a desktop launcher (no terminal)."""
    for cmd in (["zenity", "--error", "--no-markup", "--title", APP, "--text", msg],
                ["kdialog", "--title", APP, "--error", msg],
                ["notify-send", APP, msg]):
        if shutil.which(cmd[0]):
            try:
                subprocess.run(cmd, check=False)
                return
            except OSError:
                pass


def load_settings():
    try:
        with open(SETTINGS, encoding="utf-8") as fh:
            data = json.load(fh)
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def save_settings(values):
    os.makedirs(STATE_DIR, exist_ok=True)
    temp = SETTINGS + ".tmp"
    with open(temp, "w", encoding="utf-8") as fh:
        json.dump(values, fh, indent=2)
    os.replace(temp, SETTINGS)


def ask_join_approval(peer, team):
    msg = "Player %s requests to join team %d. Accept?" % (peer, team)
    try:
        if shutil.which("zenity"):
            return subprocess.run(["zenity", "--question", "--title=" + APP, "--text=" + msg]).returncode == 0
        if shutil.which("kdialog"):
            return subprocess.run(["kdialog", "--yesno", msg, "--title", APP]).returncode == 0
    except OSError:
        pass
    return False


def dialog_choice(text, rows, selected):
    """One choice from (value, label) rows through zenity/kdialog; None when cancelled."""
    labels = {label: value for value, label in rows}
    if shutil.which("zenity"):
        cells = [cell for value, label in rows for cell in ("TRUE" if value == selected else "FALSE", label)]
        p = subprocess.run(["zenity", "--list", "--radiolist", "--title=" + APP, "--text=" + text,
                            "--column=", "--column=Option"] + cells, capture_output=True, text=True)
        return labels.get(p.stdout.strip()) if p.returncode == 0 else None
    cells = [cell for value, label in rows for cell in (value, label, "on" if value == selected else "off")]
    p = subprocess.run(["kdialog", "--title", APP, "--radiolist", text] + cells, capture_output=True, text=True)
    return p.stdout.strip() if p.returncode == 0 else None


def choose_mode():
    """Fallback start screen with desktop-native dialogs. Returns session options, or None if cancelled."""
    last = load_settings()
    if not shutil.which("zenity") and not shutil.which("kdialog"):
        log("No GTK, zenity or kdialog found; defaulting to solo mode.")
        return {"mode": "solo"}
    options = {"mode": dialog_choice("Choose a game mode", [
        ("solo", "Play solo vs bots"), ("online", "Play on the community servers"), ("host", "Create co-op game"), ("join", "Join co-op game")],
        last.get("mode", "solo"))}
    if not options["mode"]:
        return None
    if options["mode"] == "join":
        text = "Host IP address"
        p = subprocess.run(["zenity", "--entry", "--title=" + APP, "--text=" + text, "--entry-text=" + last.get("host_ip", "")]
                           if shutil.which("zenity") else
                           ["kdialog", "--title", APP, "--inputbox", text, last.get("host_ip", "")], capture_output=True, text=True)
        if p.returncode:
            return None
        options["host_ip"] = p.stdout.strip()
    if options["mode"] == "host":
        addresses = [(a.split()[0], a) for a in local_ipv4_addresses()]
        if addresses:
            options["bind_ip"] = dialog_choice("Choose the address guests will connect to", addresses, addresses[0][0])
            if not options["bind_ip"]:
                return None
        splits = [("%d,%d" % (total, mine), "%d players: %d on your team, %d on the other" % (total, mine, total - mine))
                  for total in range(2, 5) for mine in range(total, 0, -1)]
        split = dialog_choice("Choose the co-op human team distribution", splits, "2,2")
        if not split:
            return None
        options["party_size"], options["host_team_size"] = map(int, split.split(","))
    return options


def local_ipv4_addresses():
    """Return local IPv4 interfaces with VPN adapters ordered before LAN."""
    try:
        out = subprocess.run(["ip", "-o", "-4", "addr", "show", "scope", "global"],
                             capture_output=True, text=True, timeout=5).stdout
    except (OSError, subprocess.SubprocessError):
        return []
    items = []
    for line in out.splitlines():
        m = re.search(r"\d+:\s+([^ ]+)\s+inet\s+(\d+\.\d+\.\d+\.\d+)", line)
        if not m: continue
        name, ip = m.groups()
        vpn = named = name.lower().startswith(("tailscale", "zt", "ham", "radmin"))
        try:
            addr = ipaddress.ip_address(ip)
            vpn = vpn or addr in ipaddress.ip_network("100.64.0.0/10") or addr in ipaddress.ip_network("25.0.0.0/8") or addr in ipaddress.ip_network("26.0.0.0/8") or addr in ipaddress.ip_network("192.168.191.0/24") or addr in ipaddress.ip_network("192.168.192.0/24") or addr in ipaddress.ip_network("10.147.0.0/16")
        except ValueError:
            pass
        items.append((0 if named else 1 if vpn else 2, name, ip))
    items.sort()
    return ["%s  (%s)" % (ip, name) for _, name, ip in items]


class AdmissionServer:
    """TCP join-only service. It has no remote account or server admin API."""
    def __init__(self, state_file, team_file, party_size, host_team_size, approve=ask_join_approval, bind_ip="0.0.0.0"):
        self._approval = approve
        self.state_file = state_file
        self.team_file = team_file
        self.party_size = max(2, min(4, int(party_size)))
        self.host_team_size = max(1, min(self.party_size, int(host_team_size)))
        try:
            with open(state_file, encoding="utf-8") as fh:
                self.guests = json.load(fh)
        except (OSError, ValueError):
            self.guests = {}
        try:
            with open(team_file, encoding="utf-8") as fh:
                self.guest_teams = json.load(fh)
        except (OSError, ValueError):
            self.guest_teams = {}
        self.session_teams = {}
        self.pending_teams = {}
        self.allowed = set()
        self.lock = threading.Lock()
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        self.sock.bind((bind_ip, 8090)); self.sock.listen(16); self.sock.settimeout(1)
        self.running = True
        threading.Thread(target=self._serve, daemon=True).start()

    def _reserve_team(self, token):
        teams = list(self.session_teams.values()) + list(self.pending_teams.values())
        team_one = sum(1 for team in teams if team == 1)
        team_two = sum(1 for team in teams if team == 2)
        if team_one < self.host_team_size - 1:
            self.pending_teams[token] = 1
            return 1
        if team_two < self.party_size - self.host_team_size:
            self.pending_teams[token] = 2
            return 2
        return 0

    def _serve(self):
        while self.running:
            try: conn, addr = self.sock.accept()
            except socket.timeout: continue
            except OSError: return
            threading.Thread(target=self._handle, args=(conn, addr), daemon=True).start()

    def _handle(self, conn, addr):
        with conn:
            try:
                conn.settimeout(30)
                raw = conn.makefile("rb").readline(4097)
                if len(raw) > 4096: return
                req = json.loads(raw.decode("utf-8"))
                if req.get("op") != "join": return
                prior = req.get("id", "")
                peer = addr[0]
                token = str(__import__("uuid").uuid4())
                with self.lock:
                    ident = self.guests.get(prior)
                    if ident and ident in self.session_teams:
                        team = self.session_teams[ident]
                        self.allowed.add(peer)
                        conn.sendall((json.dumps({"status":"accepted", "id":ident, "team":team}) + "\n").encode())
                        return
                    team = self._reserve_team(token)
                    if not team:
                        conn.sendall(b'{"status":"full","id":"","team":0}\n'); return
                if not ident and not self._approval(peer, team):
                    with self.lock: self.pending_teams.pop(token, None)
                    conn.sendall(b'{"status":"rejected","id":"","team":0}\n'); return
                ident = ident or str(__import__("uuid").uuid4())
                with self.lock:
                    self.pending_teams.pop(token, None)
                    self.guests[ident] = ident
                    self.guest_teams[ident] = team
                    self.session_teams[ident] = team
                    self.allowed.add(peer)
                    os.makedirs(os.path.dirname(self.state_file), exist_ok=True)
                    with open(self.state_file, "w", encoding="utf-8") as fh: json.dump(self.guests, fh)
                    with open(self.team_file, "w", encoding="utf-8") as fh: json.dump(self.guest_teams, fh)
                conn.sendall((json.dumps({"status":"accepted", "id":ident, "team":team}) + "\n").encode())
            except Exception as exc:
                log("Join request error: %s" % exc)

    def is_allowed(self, peer):
        with self.lock: return peer in self.allowed

    def close(self):
        self.running = False
        try: self.sock.close()
        except OSError: pass


class UdpRelay:
    def __init__(self, admission, bind_ip="0.0.0.0"):
        self.admission = admission
        self.routes = {}; self.lock = threading.Lock(); self.running = True
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        self.sock.bind((bind_ip, 7777)); self.sock.settimeout(1)
        threading.Thread(target=self._serve, daemon=True).start()

    def _serve(self):
        while self.running:
            try: data, addr = self.sock.recvfrom(65535)
            except socket.timeout: continue
            except OSError: return
            if not self.admission.is_allowed(addr[0]): continue
            with self.lock:
                upstream = self.routes.get(addr)
                if upstream is None:
                    upstream = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
                    upstream.bind(("0.0.0.0", 0)); upstream.settimeout(1)
                    self.routes[addr] = upstream
                    threading.Thread(target=self._upstream, args=(upstream, addr), daemon=True).start()
            try: upstream.sendto(data, ("127.0.0.1", 7777))
            except OSError: pass

    def _upstream(self, upstream, peer):
        while self.running:
            try: data, _ = upstream.recvfrom(65535)
            except socket.timeout: continue
            except OSError: return
            try: self.sock.sendto(data, peer)
            except OSError: return

    def close(self):
        self.running = False
        try: self.sock.close()
        except OSError: pass
        with self.lock:
            for upstream in self.routes.values():
                try: upstream.close()
                except OSError: pass
            self.routes.clear()


# ---------------------------------------------------------------- Steam / game

def steam_roots():
    home = os.path.expanduser("~")
    cands = [
        os.path.join(home, ".steam", "root"),
        os.path.join(home, ".steam", "steam"),
        os.path.join(home, ".local", "share", "Steam"),
        os.path.join(home, ".var", "app", "com.valvesoftware.Steam", "data", "Steam"),
        os.path.join(home, ".var", "app", "com.valvesoftware.Steam", ".local", "share", "Steam"),
        os.path.join(home, "snap", "steam", "common", ".local", "share", "Steam"),
    ]
    seen, out = set(), []
    for c in cands:
        if os.path.isdir(os.path.join(c, "steamapps")):
            real = os.path.realpath(c)
            if real not in seen:
                seen.add(real)
                out.append(c)
    return out


def library_folders(root):
    libs = [os.path.join(root, "steamapps")]
    for vdf in (os.path.join(root, "steamapps", "libraryfolders.vdf"),
                os.path.join(root, "config", "libraryfolders.vdf")):
        try:
            with open(vdf, encoding="utf-8", errors="replace") as fh:
                for m in re.finditer(r'"path"\s+"([^"]+)"', fh.read()):
                    libs.append(os.path.join(m.group(1).replace("\\\\", "\\"), "steamapps"))
        except OSError:
            pass
    out, seen = [], set()
    for l in libs:
        r = os.path.realpath(l)
        if os.path.isdir(l) and r not in seen:
            seen.add(r)
            out.append(l)
    return out


def is_game_dir(p):
    return bool(p) and all(case_path(os.path.join(p, name)) for name in ('Engine', 'launcher', 'spacegame/Binaries/Win64'))


def game_from_selection(path):
    """The game folder for a folder the player picked: itself, a parent, or steamapps/common/Space below it."""
    current = os.path.abspath(path)
    for below in ("", "Space", "common/Space", "steamapps/common/Space"):
        candidate = case_path(os.path.join(current, below))
        if is_game_dir(candidate):
            return candidate
    while os.path.dirname(current) != current:
        current = os.path.dirname(current)
        if is_game_dir(current):
            return current
    return None


def find_compatdata(lib, roots):
    """The game's Proton prefix: beside its own library, else any Steam library that has one."""
    beside = os.path.join(lib, "compatdata", APPID)
    if os.path.isdir(beside) or os.path.basename(os.path.normpath(lib)).lower() == "steamapps":
        return beside
    for root in roots:
        for other in library_folders(root):
            if os.path.isdir(os.path.join(other, "compatdata", APPID)):
                return os.path.join(other, "compatdata", APPID)
    return os.path.join(STATE_DIR, "compatdata", APPID)


def find_game(roots):
    env = os.environ.get("FSO_GAME_DIR")
    if env:
        if is_game_dir(env):
            return env, os.path.normpath(os.path.join(env, "..", ".."))
        fail("FSO_GAME_DIR does not look like the Fractured Space folder:\n" + env)
    chosen = load_settings().get("game_dir")
    if chosen and is_game_dir(chosen):
        return chosen, os.path.normpath(os.path.join(chosen, "..", ".."))
    for root in roots:
        for lib in library_folders(root):
            p = case_path(os.path.join(lib, "common", "Space"))
            if is_game_dir(p):
                return p, lib
    return None, None


def owning_root(roots, lib):
    """The Steam client whose library holds the game (native and Flatpak Steam can coexist)."""
    real = os.path.realpath(lib)
    for root in roots:
        if real in [os.path.realpath(l) for l in library_folders(root)]:
            return root
    return roots[0] if roots else os.path.expanduser("~/.steam/root")


def proton_version_key(path):
    name = os.path.basename(os.path.dirname(path))
    nums = [int(n) for n in re.findall(r"\d+", name)]
    stable = 0 if "experimental" in name.lower() else 1  # prefer numbered releases
    return (stable, nums)


def find_protons(roots):
    """Every installed Proton script, the automatic choice first."""
    found = []
    for root in roots:
        for lib in library_folders(root):
            found += glob.glob(os.path.join(glob.escape(lib), "common", "Proton*", "proton"))
        found += glob.glob(os.path.join(glob.escape(root), "compatibilitytools.d", "*", "proton"))
    for extra in ("/usr/share/steam/compatibilitytools.d", "/usr/local/share/steam/compatibilitytools.d"):
        found += glob.glob(os.path.join(extra, "*", "proton"))
    unique = {os.path.realpath(f): f for f in found if os.path.isfile(f)}
    # Prefer Valve's numbered Proton, then GE/custom builds, then Experimental
    return sorted(unique.values(), reverse=True, key=lambda f: (
        bool(re.match(r"Proton \d", os.path.basename(os.path.dirname(f)))),) + proton_version_key(f))


def find_proton(roots, preferred=None):
    env = os.environ.get("FSO_PROTON")
    if env:
        p = env if os.path.basename(env) == "proton" else os.path.join(env, "proton")
        if os.path.isfile(p):
            return p
        fail("FSO_PROTON does not point to a Proton install:\n" + env)
    if preferred and os.path.isfile(preferred):
        return preferred
    found = find_protons(roots)
    return found[0] if found else None


# ---------------------------------------------------------------- patch

sha256_file = bootstrapper_paks.sha256_file


def resolve_dest(game, rel):
    """On-disk target of a patch file, matching existing folders case-insensitively like Wine."""
    dest = case_path(os.path.join(game, rel))
    if dest:
        return dest
    folder = case_path(os.path.dirname(os.path.join(game, rel)))
    if not folder and os.path.dirname(rel) in CREATE_DIRS:
        folder = os.path.join(case_path(os.path.join(game, os.path.dirname(os.path.dirname(rel)))) or "",
                              os.path.basename(os.path.dirname(rel)))
    return os.path.join(folder, os.path.basename(rel)) if folder else None


def keep_original(game, rel, current):
    """Record the file the patch replaces, once, so --restore can undo every update."""
    saved = os.path.join(game, BACKUP_DIR, rel)
    if os.path.exists(saved) or os.path.exists(saved + ".fso-absent"):
        return
    os.makedirs(os.path.dirname(saved), exist_ok=True)
    if os.path.isfile(current):
        shutil.copy2(current, saved)
    else:
        open(saved + ".fso-absent", "w").close()


def write_verified(source, dest, sha):
    """Replace a game file only once the complete, verified copy is on disk."""
    temp = dest + ".fso-tmp"
    try:
        shutil.copyfile(source, temp)
        if sha256_file(temp) != sha:
            fail("Could not write a valid copy of %s. Check the free disk space." % os.path.basename(dest))
        if os.path.exists(dest):
            shutil.copymode(dest, temp)
        os.replace(temp, dest)
    finally:
        if os.path.exists(temp):
            os.unlink(temp)


def prepare_server(game):
    """Give the co-op wrapper the spserver.exe name; the real server moves to spserver_original.exe.

    Returns where the patched dedicated server belongs, or None if the game has no server.
    """
    server = case_path(os.path.join(game, SERVER_EXE_REL))
    wrapper = os.path.join(DATA_DIR, "spserver-wrapper.exe")
    folder = case_path(os.path.dirname(os.path.join(game, SERVER_EXE_REL)))
    original = os.path.join(folder, SERVER_ORIGINAL) if folder else ""
    if not server:
        return None
    is_wrapper = os.path.getsize(server) < WRAPPER_MAX_SIZE
    if not is_wrapper:
        keep_original(game, SERVER_EXE_REL, server)
    if not os.path.isfile(wrapper):
        return original if is_wrapper and os.path.isfile(original) else server
    if not os.path.isfile(original):
        if is_wrapper:
            fail("The dedicated server is missing from the game folder. Verify the game files in Steam, then try again.")
        shutil.copy2(server, original)
    if sha256_file(server) != sha256_file(wrapper):
        write_verified(wrapper, server, sha256_file(wrapper))
        log("Installed co-op server wrapper (original backed up).")
    return original


def patch_game(game):
    log("Checking game patch...")
    offline_marker = os.path.join(game, OFFLINE_MARKER)
    bootlegger_marker = os.path.join(game, "bootlegger.json")
    targets = {}
    for src, rel, sha in PATCH:
        targets[src] = resolve_dest(game, rel)
        if not targets[src]:
            fail('A required game folder is missing: ' + os.path.dirname(rel) + '. Verify the Steam installation before retrying.')
    if os.path.isfile(bootlegger_marker) and not os.path.isfile(offline_marker):
        for src, rel, sha in PATCH:
            if not os.path.isfile(targets[src]) or sha256_file(targets[src]) != sha:
                fail("A different online Bootstrapper patch is active in this game folder. "
                     "It was left untouched. Update or uninstall that patch, then try again.")
    server = prepare_server(game)
    for src, rel, sha in PATCH:
        dest = targets[src]
        if rel == SERVER_EXE_REL:
            if not server:
                continue
            dest = server
        elif rel.startswith(bootstrapper_paks.FOLDER + "/"):
            dest = bootstrapper_paks.install_path(dest)
        if os.path.isfile(dest) and sha256_file(dest) == sha:
            continue
        srcp = os.path.join(PATCH_DIR, src)
        if sha256_file(srcp) != sha:
            fail("Bundled patch file is corrupted: " + src)
        if rel != SERVER_EXE_REL:  # prepare_server already kept the original server
            keep_original(game, rel, dest)
        if os.path.dirname(rel) in CREATE_DIRS:
            os.makedirs(os.path.dirname(dest), exist_ok=True)
        write_verified(srcp, dest, sha)
        log("  patched " + src)
    for name in RETIRED_PAKS:
        old = case_path(os.path.join(game, 'spacegame/Content/Paks', name))
        if old and os.path.isfile(old):
            recovery = os.path.join(STATE_DIR, 'disabled-paks')
            os.makedirs(recovery, exist_ok=True)
            saved = os.path.join(recovery, uuid.uuid4().hex + '-' + name)
            shutil.copy2(old, saved)
            os.unlink(old)
            log('Retired superseded or secondary fleet PAK (recovery copy retained): ' + name)
    with open(offline_marker, "w") as fh:
        fh.write('{"version":%d,"status":"ok"}' % PATCH_LEVEL)
    log("Patch OK (level %d)" % PATCH_LEVEL)


def is_patched(game):
    return os.path.isfile(os.path.join(game, OFFLINE_MARKER))


def restore_game(game):
    """Undo the patch from the backups. Player profiles and mods added by the player are kept."""
    backup = os.path.join(game, BACKUP_DIR)
    if not os.path.isdir(backup):
        fail("There is no backup of the original files in the game folder. Use \"Verify integrity of game files\" in Steam.")
    if game_running():
        fail("Fractured Space is running. Close it first.")
    known = {rel: sha for _, rel, sha in PATCH}
    for base, _, names in os.walk(backup):
        for name in names:
            saved = os.path.join(base, name)
            rel = os.path.relpath(saved, backup).replace(os.sep, "/")
            if rel.endswith(".fso-absent"):
                rel = rel[:-len(".fso-absent")]
                added = resolve_dest(game, rel)
                for path in (added, added + bootstrapper_paks.DISABLED) if added else ():
                    if os.path.isfile(path) and sha256_file(path) == known.get(rel):
                        os.unlink(path)
            else:
                dest = resolve_dest(game, rel) or os.path.join(game, rel)
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                write_verified(saved, dest, sha256_file(saved))
    server = case_path(os.path.join(game, SERVER_EXE_REL))
    original = case_path(os.path.join(game, os.path.dirname(SERVER_EXE_REL), SERVER_ORIGINAL))
    if original and server and os.path.getsize(server) > WRAPPER_MAX_SIZE:
        os.unlink(original)
    # Linux releases before 1.6.0 added these without recording that they were absent.
    for name, rel, sha in PATCH:
        added = case_path(os.path.join(game, rel)) if name.startswith("Makichika_") else None
        if added and not os.path.exists(os.path.join(backup, rel)) and sha256_file(added) == sha:
            os.unlink(added)
    marker = os.path.join(game, OFFLINE_MARKER)
    if os.path.isfile(marker):
        os.unlink(marker)
    paks = bootstrapper_paks.folder_path(game)
    if paks and os.path.isdir(paks) and not os.listdir(paks):
        os.rmdir(paks)
    shutil.rmtree(backup)
    log("Original game files restored.")


# ---------------------------------------------------------------- display

def screen_size():
    if shutil.which("xrandr"):
        try:
            out = subprocess.run(["xrandr", "--current"], capture_output=True, text=True, timeout=5).stdout
            m = re.search(r"^\S+ connected primary (\d+)x(\d+)", out, re.M) or \
                re.search(r"^\S+ connected (\d+)x(\d+)", out, re.M) or \
                re.search(r"current (\d+) x (\d+)", out)
            if m:
                return int(m.group(1)), int(m.group(2))
        except (OSError, subprocess.SubprocessError):
            pass
    # No xrandr (minimal Wayland desktops): first mode of a connected output is its native one.
    for status_file in sorted(glob.glob("/sys/class/drm/card*-*/status")):
        try:
            with open(status_file) as fh:
                if fh.read().strip() != "connected":
                    continue
            with open(os.path.join(os.path.dirname(status_file), "modes")) as fh:
                m = re.match(r"(\d+)x(\d+)", fh.readline())
            if m:
                return int(m.group(1)), int(m.group(2))
        except OSError:
            pass
    return None


def configure_display(prefix):
    """Windowed fullscreen at the screen resolution (in the Proton prefix)."""
    cfg_dir = os.path.join(prefix, "pfx", "drive_c", "users", "steamuser", "AppData", "Local",
                           "spacegame", "Saved", "Config", "WindowsNoEditor")
    os.makedirs(cfg_dir, exist_ok=True)
    ini = os.path.join(cfg_dir, "GameUserSettings.ini")
    text = ""
    if os.path.isfile(ini):
        with open(ini, encoding="utf-8-sig", errors="replace") as fh:
            text = fh.read()
    section = "[/Script/spacegame.SpaceUserSettings]"
    if section not in text:
        text = text.rstrip() + ("\n\n" if text else "") + section + "\n"
    values = {"FullscreenMode": "1", "LastConfirmedFullscreenMode": "1", "PreferredFullscreenMode": "1"}
    size = screen_size()
    if size:
        w, h = map(str, size)
        values.update({"ResolutionSizeX": w, "ResolutionSizeY": h,
                       "LastUserConfirmedResolutionSizeX": w, "LastUserConfirmedResolutionSizeY": h,
                       "DesiredScreenWidth": w, "DesiredScreenHeight": h})
    for k, v in values.items():
        rx = re.compile(r"(?m)^" + re.escape(k) + r"=.*$")
        if rx.search(text):
            text = rx.sub(k + "=" + v, text)
        else:
            i = text.index(section) + len(section)
            text = text[:i] + "\n" + k + "=" + v + text[i:]
    with open(ini, "w", encoding="utf-8") as fh:
        fh.write(text)
    log("Display: windowed fullscreen" + (" %sx%s" % size if size else ""))


# ---------------------------------------------------------------- local Fireline server

CANNED, BY_PATH, BY_SHAPE = {}, {}, {}
PROFILE = None
UUID_PART = re.compile(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", re.I)


def path_shape(path):
    """('o/player_info/*', '<object id>'): object ids derive from the player identity."""
    found = UUID_PART.search(path)
    return UUID_PART.sub("*", path), found.group(0) if found else ""


def recorded_response(method, path):
    """Recorded (status, body) for a request, or None.

    The recordings belong to one account. A personal identity asks for its own licenses,
    player_info, crew_meta... under other ids: answer with the recorded object of the same
    kind, carrying the id that was asked for.
    """
    item = CANNED.get((method, path)) or BY_PATH.get(path)
    if item:
        return item
    shape, wanted = path_shape(path)
    item = BY_SHAPE.get((method, shape)) or BY_SHAPE.get(("GET", shape)) if wanted else None
    if not item:
        return None
    status, payload, recorded = item
    return status, payload.replace(recorded.encode(), wanted.encode())


def load_responses():
    global PROFILE
    PROFILE = ProfileStore(os.path.join(STATE_DIR, "profiles"), ACTIVE_IDENTITY)
    with open(RESPONSES, encoding="utf-8") as fh:
        for e in json.load(fh):
            url = e["request"]["url"]
            path = url[len(PREFIX):] if url.startswith(PREFIX) else url
            path = path.split("?", 1)[0]
            item = (e["response"]["status_code"], e["response"]["content"].encode("utf-8"))
            PROFILE.register(path, item[1])
            CANNED[(e["request"]["method"], path)] = item
            BY_PATH[path] = item
            shape, recorded = path_shape(path)
            if recorded:
                BY_SHAPE[(e["request"]["method"], shape)] = item + (recorded,)


class Handler(http.server.BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, *args):
        pass

    def _handle(self):
        length = int(self.headers.get("Content-Length") or 0)
        body = self.rfile.read(length) if length else b""
        path, _, query = self.path.lstrip("/").partition("?")
        personal = PROFILE.handle(self.command, path, body) if PROFILE else None
        if path == 'bootstrapper/launch-check':
            status, payload = 200, json.dumps({'nonce': LAUNCH_NONCE}).encode('utf-8')
        elif personal is not None:
            status, payload = 200, rewrite_identity_payload(personal)
        elif not path:
            status, payload = 200, b"Fireline Emulator for Fractured Space (offline launcher)"
            log(self.command + " /")
        else:
            item = recorded_response(self.command, path)
            if item:
                status, payload = item
                if ACTIVE_IDENTITY != RECORDED_IDENTITY:
                    payload = rewrite_identity_payload(payload)
                log("hit  %s /%s" % (self.command, path))
            else:
                status, payload = 200, b"{}"
                log("MISS %s /%s%s %s" % (self.command, path, "?" + query if query else "",
                                          body[:200].decode("utf-8", "replace")))
        self.send_response(status)
        self.send_header("Content-Type", "application/json")
        self.send_header("Content-Length", str(len(payload)))
        if path == 'bootstrapper/launch-check':
            self.send_header('Access-Control-Allow-Origin', '*')
            self.send_header('Cache-Control', 'no-store')
        self.end_headers()
        if self.command != "HEAD":
            self.wfile.write(payload)

    do_GET = do_POST = do_PUT = do_DELETE = do_PATCH = do_HEAD = _handle


class Server(socketserver.ThreadingMixIn, http.server.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def start_server():
    global PORT
    load_responses()
    try:
        srv = Server(("127.0.0.1", PORT), Handler)
        PORT = srv.server_address[1]
    except OSError as e:
        fail("Port %d is in use (is the offline launcher already running?)\n%s" % (PORT, e))
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    log("Local server on http://127.0.0.1:%d" % PORT)
    return srv


# ---------------------------------------------------------------- session

def game_running():
    """Look at each process's own program name, so an editor or shell mentioning the game does not count."""
    for path in glob.glob("/proc/[0-9]*/cmdline"):
        try:
            with open(path, "rb") as fh:
                program = fh.read().split(b"\0", 1)[0]
        except OSError:
            continue
        if re.split(rb"[\\/]", program)[-1].lower() == b"fractured space.exe":
            return True
    return False


def load_player_id():
    path = os.path.join(STATE_DIR, "player-id")
    try:
        with open(path, encoding="utf-8") as fh:
            return str(uuid.UUID(fh.read().strip()))
    except (OSError, ValueError):
        return save_player_id(str(uuid.uuid4()))


def save_player_id(player_id):
    with open(os.path.join(STATE_DIR, "player-id"), "w", encoding="utf-8") as fh:
        fh.write(player_id)
    return player_id


def join_host(host, player_id):
    """Ask the host to admit this player. Returns (identity, team) assigned by the host."""
    try:
        with socket.create_connection((host, 8090), timeout=10) as client:
            client.settimeout(120)  # the host approves new players by hand
            client.sendall((json.dumps({"op": "join", "id": player_id}) + "\n").encode())
            response = json.loads(client.makefile("rb").readline().decode())
    except (OSError, ValueError) as error:
        fail("Could not join host %s on TCP 8090:\n%s" % (host, error))
    if response.get("status") == "full":
        fail("The host's selected co-op player capacity is full.")
    if response.get("status") != "accepted":
        fail("The host rejected the join request.")
    return response["id"], int(response.get("team", 2))


def write_launch_flag(game, safe_mode, offline=True):
    """Tell the game's mode picker whether this session is offline and which episodes are installed."""
    path = resolve_dest(game, "spacegame/Content/UIResources/frontend/views/gamemodes/bootstrapper-launch.json")
    with open(path, "w", encoding="utf-8") as stream:
        json.dump({"offline": offline, "check": "http://127.0.0.1:%d/bootstrapper/launch-check" % PORT,
                   "nonce": LAUNCH_NONCE, "events": bootstrapper_paks.event_episodes(game, PATCH, safe_mode)}, stream)

    def clear():
        try:
            with open(path, encoding="utf-8") as stream:
                if json.load(stream).get("nonce") != LAUNCH_NONCE:
                    return
            os.unlink(path)
        except (OSError, ValueError):
            pass
    return clear


def session_environment(options, lib, roots, compat, player_id, team):
    env = dict(os.environ)
    for name in ("FSO_COOP_MODE", "FSO_COOP_HOST", "FSO_COOP_TEAM", "FSO_SERVER_URL_EXTRA", "FSO_PLAYER_ID"):
        env.pop(name, None)
    env.update({
        "STEAM_COMPAT_DATA_PATH": compat,
        "STEAM_COMPAT_CLIENT_INSTALL_PATH": owning_root(roots, lib),
        "SteamAppId": APPID,
        "SteamGameId": APPID,
        "OPENSSL_ia32cap": ":~0x20000000",
    })
    if options["mode"] != "online":
        env["FSO_PLAYER_ID"] = player_id
    if options["mode"] == "host":
        party, mine = options["party_size"], options["host_team_size"]
        env.update({"FSO_COOP_MODE": "host", "FSO_COOP_TEAM": "1",
                    "FSO_BIND_HOST": options.get("bind_ip") or "0.0.0.0",
                    "FSO_SERVER_URL_EXTRA": "?coop=1" if mine == party else
                    "?coop=0?team1Players=%d?team2Players=%d" % (mine, party - mine)})
    elif options["mode"] == "join":
        env.update({"FSO_COOP_MODE": "guest", "FSO_COOP_HOST": options["host_ip"], "FSO_COOP_TEAM": str(team)})
    return env


def validate_options(options):
    mode = options["mode"]
    if mode in ("host", "join") and not os.path.isfile(os.path.join(DATA_DIR, "spserver-wrapper.exe")):
        fail("This build does not include spserver-wrapper.exe, which co-op needs. See Building in the README.")
    if mode == "host":
        options["party_size"] = int(options.get("party_size") or 2)
        options["host_team_size"] = int(options.get("host_team_size") or options["party_size"])
        if not 2 <= options["party_size"] <= 4 or not 1 <= options["host_team_size"] <= options["party_size"]:
            fail("Choose 2-4 human players and a host-team size from 1 to that total.")
    if mode == "join":
        try:
            options["host_ip"] = str(ipaddress.ip_address((options.get("host_ip") or "").strip()))
        except ValueError:
            fail("Enter the host's IP address.")


def launch(options, status=lambda percent, text: None, approve=ask_join_approval):
    """Patch and run the game for one session; returns when the game closes.

    options: mode (solo/online/host/join), host_ip, bind_ip, party_size, host_team_size,
    safe_mode, proton (path to a 'proton' script) and use_runtime.
    """
    global ACTIVE_IDENTITY, PORT
    options = dict(options)
    validate_options(options)
    status(5, "Finding the game…")
    roots = steam_roots()
    game, lib = find_game(roots)
    if not game:
        fail("Fractured Space was not found in your Steam libraries.\n"
             "Install it from Steam, or set FSO_GAME_DIR=/path/to/steamapps/common/Space")
    log("Game: " + game)
    if game_running():
        fail("Fractured Space is already running. Close it first.")
    proton = find_proton(roots, options.get("proton"))
    if not proton:
        fail("No Proton installation found.\n"
             "Install one from Steam (e.g. 'Proton 9.0' in the Tools section of your library), "
             "or set FSO_PROTON=/path/to/Proton")
    log("Proton: " + proton)
    online = options["mode"] == "online"
    account = online_account.Account(STATE_DIR) if online else None
    if online:
        status(10, "Signing in to the community server…")
        try:
            notice = account.check()
        except (online_account.SignInError, online_account.BackendError) as error:
            fail(str(error))
        if notice:
            log("Community server: " + str(notice))

    closers = []
    try:
        status(15, "Checking the game patch…")
        try:
            patch_game(game)
        except PermissionError as error:
            fail("No permission to patch the game folder:\n%s" % error)
        safe_mode = bool(options.get("safe_mode"))
        for pak in bootstrapper_paks.list_paks(game, PATCH):
            if pak["enabled"] and (not pak["shipped"] or pak["modified"]) and not safe_mode:
                log("Extra pak not supplied by this launcher: " + pak["name"])

        player_id, team = load_player_id(), 1
        if options["mode"] == "host":
            bind_ip = options.get("bind_ip") or "0.0.0.0"
            try:
                admission = AdmissionServer(os.path.join(STATE_DIR, "approved-guests.json"),
                                            os.path.join(STATE_DIR, "approved-guest-teams.json"),
                                            options["party_size"], options["host_team_size"], approve, bind_ip)
                closers.append(admission.close)
                closers.append(UdpRelay(admission, bind_ip).close)
            except OSError as error:
                fail("Could not open TCP 8090 / UDP 7777 for co-op: %s" % error)
            log("Co-op admission listening on TCP 8090; approved UDP relay on 7777")
        elif options["mode"] == "join":
            status(40, "Waiting for the host to accept…")
            player_id, team = join_host(options["host_ip"], player_id)
            save_player_id(player_id)
        ACTIVE_IDENTITY = player_id

        compat = find_compatdata(lib, roots)
        os.makedirs(compat, exist_ok=True)
        try:
            configure_display(compat)
        except Exception as error:  # never block the launch on this
            log("Display config failed: %s" % error)

        if online:
            # No local server, match recorder or personal profile: the community backend owns this account.
            backend, sign_in = online_account.BACKEND, account.token
        else:
            status(55, "Starting the local server…")
            PORT = int(os.environ.get("FSO_PORT", "0"))
            server = start_server()
            closers.append(server.server_close)
            closers.append(server.shutdown)
            backend, sign_in = "http://127.0.0.1:%d" % PORT, "offline"
        clear_flag = write_launch_flag(game, safe_mode, offline=not online)
        closers.append(clear_flag)
        atexit.register(clear_flag)

        libraries = list(dict.fromkeys(l for root in roots for l in library_folders(root)))
        game_args = ["-flhost=" + backend, "-discord=" + sign_in, "-culture=en-GB"]
        if safe_mode:
            game_args.append(bootstrapper_paks.SAFE_MODE_ARG)
        try:
            args, env = launch_command(proton, libraries, game, game_args,
                                       session_environment(options, lib, roots, compat, player_id, team),
                                       use_runtime=options.get("use_runtime", True) and os.environ.get("FSO_USE_RUNTIME", "1") != "0")
        except RuntimeError as error:
            fail(str(error))
        status(70, "Starting Proton…")
        run_game(args, env, game, compat, status, record=not online)
    finally:
        for close in reversed(closers):
            close()
    log("Game closed.")


def run_game(args, env, game, compat, status, record=True):
    recorder = MatchRecorder(os.path.join(compat, "pfx", "drive_c", "users", "steamuser", "AppData", "Local",
                                          "spacegame", "Saved", "FracturedSpace", "fso-results.json"), PROFILE, log)
    poll = recorder.poll if record else lambda: None
    logs_dir = os.path.join(STATE_DIR, "logs")
    os.makedirs(logs_dir, exist_ok=True)
    log_path = os.path.join(logs_dir, "last-launch.log")
    exe = case_path(os.path.join(game, GAME_EXE_REL))
    log("Starting game...")
    with open(log_path, "wb") as launch_log:
        try:
            process = subprocess.Popen(args, cwd=os.path.dirname(exe), env=env, stdin=subprocess.DEVNULL,
                                       stdout=launch_log, stderr=subprocess.STDOUT)
        except OSError as error:
            fail("Could not start Proton:\n%s" % error)
        started = False
        # The game can outlive the Proton process, so wait for both.
        while process.poll() is None or (started and game_running()):
            if not started and game_running():
                started = True
                status(100, "Fractured Space is running")
            poll()
            time.sleep(1)
        poll()
    if not started and process.returncode:
        fail("Proton stopped before the game started (code %d).\nSee %s" % (process.returncode, log_path))


# ---------------------------------------------------------------- main

def window_lock():
    """Held while the launcher window is open. Returns None if another window holds it."""
    stream = open(os.path.join(STATE_DIR, "window.lock"), "w")
    try:
        fcntl.flock(stream, fcntl.LOCK_EX | fcntl.LOCK_NB)
        return stream
    except OSError:
        stream.close()
        return None


def launcher_window_open():
    lock = window_lock()
    if lock:
        lock.close()
    return lock is None


def parse_arguments(argv):
    parser = argparse.ArgumentParser(description="Play Fractured Space offline through Proton.")
    action = parser.add_mutually_exclusive_group()
    action.add_argument("--solo", action="store_true", help="start solo without the launcher window")
    action.add_argument("--online", action="store_true", help="play on the community servers with the signed-in account")
    action.add_argument("--host", action="store_true", help="host co-op with the last used settings")
    action.add_argument("--join", metavar="IP", help="join a co-op host")
    action.add_argument("--patch-only", action="store_true", help="apply the game patch and exit")
    action.add_argument("--restore", action="store_true", help="put the original game files back")
    action.add_argument("--server-only", action="store_true", help="run only the local server")
    parser.add_argument("link", nargs="?", help=argparse.SUPPRESS)  # fracturedspace:// sign-in link
    parser.add_argument("--safe-mode", action="store_true", default=None, help="start without any extra paks")
    return parser.parse_args(argv)


def main(argv=None):
    args = parse_arguments(sys.argv[1:] if argv is None else argv)
    os.makedirs(STATE_DIR, exist_ok=True)
    if args.link:
        accepted = online_account.Account(STATE_DIR).accept_link(args.link)
        if not accepted:
            show_error("This sign-in link was not requested by the launcher or has expired.\n"
                       "Open the launcher, choose Online and sign in again.")
            return 1
        if launcher_window_open():
            return 0  # the open window picks the sign-in up
    open(LOG, "w").close()
    options = load_settings()
    if args.link:
        options["mode"] = "online"
    # Logout or "kill": leave through the normal cleanup instead of dying half way.
    signal.signal(signal.SIGTERM, lambda *_: sys.exit(1))
    if args.safe_mode:
        options["safe_mode"] = True
    try:
        if args.server_only:
            start_server()
            threading.Event().wait()
        if args.patch_only or args.restore:
            game, _ = find_game(steam_roots())
            if not game:
                fail("Fractured Space was not found in your Steam libraries.")
            (restore_game if args.restore else patch_game)(game)
            return 0
        if args.solo or args.online or args.host or args.join:
            options.update(mode="solo" if args.solo else "online" if args.online else "host" if args.host else "join")
            if args.join:
                options["host_ip"] = args.join
        else:
            try:
                import launcher_gtk
            except (ImportError, ValueError) as error:
                log("GTK launcher unavailable (%s); using dialogs." % error)
            else:
                if launcher_gtk.available():
                    return launcher_gtk.run(sys.modules[__name__], options)
            chosen = choose_mode()
            if chosen is None:
                return 0
            options.update(chosen)
            save_settings({k: v for k, v in options.items() if k != "safe_mode" or not args.safe_mode})
        launch(options, lambda percent, text: log(text))
        return 0
    except (LaunchError, OSError) as error:
        log("ERROR: %s" % error)
        show_error(str(error))
        return 1


if __name__ == "__main__":
    sys.exit(main())
