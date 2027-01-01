"""GTK 3 window for the Linux launcher: one-click setup, play modes, extra paks and settings.

Artwork and fonts are read from the player's own game folder; none are redistributed.
`core` is the fso_linux module, which does all the work.
"""
import ctypes
import ctypes.util
import os
import threading

import gi
gi.require_version("Gtk", "3.0")
gi.require_version("Gdk", "3.0")
from gi.repository import Gdk, GdkPixbuf, Gio, GLib, Gtk, Pango  # noqa: E402

import bootstrapper_paks  # noqa: E402
import online_account  # noqa: E402

UI = "spacegame/Content/UIResources/frontend/"
WIDTH, HEIGHT = 1080, 680
CARD = (234, 140)
MODES = (
    ("solo", "SOLO VS AI", "Conquest, Frontline, legacy episodes and events against bots.",
     "views/gamemodes/images/large/solo-conquest.png"),
    ("online", "ONLINE", "Community servers and matchmaking. Needs a Discord account.",
     "views/gamemodes/images/large/pvp.png"),
    ("host", "HOST CO-OP", "Open a match and approve the friends who join you.",
     "views/gamemodes/images/large/quickplay.png"),
    ("join", "JOIN CO-OP", "Connect to a friend's match over LAN or VPN.",
     "views/gamemodes/images/large/discovery-coop.png"),
)
CSS = b"""
window, .root { background-color: #070a10; color: #dfe7ef; }
.root { font-size: 10.5pt; }
.brand, .edition, .section, .nav, .card-title, .play { font-family: "Aero Matics Display", sans-serif; }
.shade { background-image: linear-gradient(to bottom, rgba(5,8,14,.35), rgba(5,8,14,.82) 55%, rgba(5,8,14,.97)); }
.brand { font-size: 21pt; letter-spacing: 7px; color: #ffffff; }
.edition { font-size: 9pt; letter-spacing: 4px; color: #ffa63d; }
.section { font-size: 9.5pt; letter-spacing: 3px; color: #ffa63d; }
.dim { color: #93a3b5; }
.warn { color: #ffbf6b; }
.bad { color: #ff7a6b; }
.panel { background-color: rgba(11,17,26,.86); border: 1px solid rgba(120,150,180,.22); padding: 16px 18px; }
button { background-image: none; background-color: rgba(24,35,50,.92); color: #dfe7ef; text-shadow: none;
         box-shadow: none; border: 1px solid rgba(120,150,180,.35); border-radius: 2px; padding: 7px 16px; }
button:hover { background-color: #24364c; border-color: #6d8cab; }
button:focus { outline: 1px solid #ffb04d; outline-offset: -3px; }
button:disabled { color: #66727f; background-color: rgba(18,24,33,.8); }
.nav { background-color: transparent; border: none; border-bottom: 2px solid transparent; letter-spacing: 2px; }
.nav:hover { background-color: rgba(255,255,255,.06); }
.nav:checked { color: #ffa63d; border-bottom-color: #ffa63d; }
.card { padding: 0; background-color: rgba(11,17,26,.9); border: 2px solid rgba(120,150,180,.28); }
.card:hover { border-color: #ffc98a; background-color: rgba(20,31,45,.94); }
.card:checked { border-color: #ffa022; background-color: rgba(44,31,14,.92); }
.card-title { font-size: 13.5pt; letter-spacing: 2px; color: #ffffff; }
.play { background-image: linear-gradient(to bottom, #ffb84f, #f08a1d); color: #1a1006; border: 1px solid #ffd08a;
        font-size: 16pt; font-weight: bold; letter-spacing: 4px; padding: 10px 46px; }
.play:hover { background-image: linear-gradient(to bottom, #ffcb78, #fb9b31); }
.play:disabled { background-image: none; background-color: #3a3022; color: #9a8a70; border-color: #5a4a30; }
entry, spinbutton, combobox button { background-image: none; background-color: #121b28; color: #dfe7ef;
        border: 1px solid rgba(120,150,180,.35); border-radius: 2px; }
progressbar trough { min-height: 5px; background-color: #17212e; border: none; }
progressbar progress { min-height: 5px; background-image: none; background-color: #ffa022; border: none; }
list, row, checkbutton { background-color: transparent; color: #dfe7ef; }
row { border-bottom: 1px solid rgba(120,150,180,.16); padding: 8px 2px; }
switch:checked { background-image: none; background-color: #e08a1e; }
"""


def available():
    return bool(Gtk.init_check([])[0])


def label(text="", *classes, wrap=False, xalign=0.0):
    widget = Gtk.Label(label=text, xalign=xalign)
    if wrap:
        widget.set_line_wrap(True)
        widget.set_max_width_chars(26)
    elif "dim" in classes:
        widget.set_ellipsize(Pango.EllipsizeMode.END)  # a long line must not widen the fixed-size window
    for name in classes:
        widget.get_style_context().add_class(name)
    return widget


def styled(widget, *classes):
    for name in classes:
        widget.get_style_context().add_class(name)
    return widget


def box(vertical=True, spacing=8, **margins):
    widget = Gtk.Box(orientation=Gtk.Orientation.VERTICAL if vertical else Gtk.Orientation.HORIZONTAL, spacing=spacing)
    for side, value in margins.items():
        getattr(widget, "set_margin_" + side)(value)
    return widget


def cover(path, width, height):
    """Scale and centre-crop an image to exactly width x height; None if it cannot be read."""
    try:
        source = GdkPixbuf.Pixbuf.new_from_file(path)
    except GLib.Error:
        return None
    scale = max(width / source.get_width(), height / source.get_height())
    scaled = source.scale_simple(max(width, round(source.get_width() * scale)),
                                 max(height, round(source.get_height() * scale)), GdkPixbuf.InterpType.BILINEAR)
    return scaled.new_subpixbuf((scaled.get_width() - width) // 2, (scaled.get_height() - height) // 2, width, height)


class Launcher:
    def __init__(self, core, options):
        self.core, self.options = core, options
        self.busy = False
        self.account = online_account.Account(core.STATE_DIR)
        self.account_stamp = self.stamp()
        self.roots = core.steam_roots()
        try:
            self.game, self.lib = core.find_game(self.roots)
        except core.LaunchError:
            self.game = self.lib = None
        self.load_fonts()
        provider = Gtk.CssProvider()
        provider.load_from_data(CSS)
        Gtk.StyleContext.add_provider_for_screen(Gdk.Screen.get_default(), provider,
                                                 Gtk.STYLE_PROVIDER_PRIORITY_APPLICATION)
        self.window = Gtk.Window(title=core.APP)
        self.window.set_default_size(WIDTH, HEIGHT)
        self.window.set_resizable(False)
        self.window.set_position(Gtk.WindowPosition.CENTER)
        self.window.set_icon_name("fractured-space-offline")
        self.window.connect("delete-event", self.on_close)
        self.build()
        self.refresh()
        self.window.show_all()
        self.stack.set_visible_child_name("play" if self.installed() else "setup")
        self.show_mode_options()
        self.show_account()
        GLib.timeout_add(700, self.watch_sign_in)

    def asset(self, relative):
        found = self.core.case_path(os.path.join(self.game, UI + relative)) if self.game else None
        return found or ""

    def load_fonts(self):
        name = ctypes.util.find_library("fontconfig")
        if not name:
            return
        config = ctypes.CDLL(name)
        for weight in ("Regular", "Bold"):
            path = self.asset("fonts/AeroMaticsDisplay/Aero Matics Display %s.ttf" % weight)
            if path:
                config.FcConfigAppFontAddFile(None, os.fsencode(path))

    def installed(self):
        return bool(self.game) and self.core.is_patched(self.game)

    # ------------------------------------------------------------ layout

    def build(self):
        overlay = Gtk.Overlay()
        styled(overlay, "root")
        self.window.add(overlay)
        backdrop = cover(self.asset("images/bg.jpg"), WIDTH, HEIGHT)
        overlay.add(Gtk.Image.new_from_pixbuf(backdrop) if backdrop else Gtk.Box())
        overlay.add_overlay(styled(Gtk.Box(), "shade"))

        page = box(spacing=18, start=34, end=34, top=26, bottom=24)
        overlay.add_overlay(page)
        header = box(False, 14)
        brand = box(spacing=0)
        brand.pack_start(label("FRACTURED SPACE", "brand"), False, False, 0)
        brand.pack_start(label("OFFLINE  ·  ONLINE  ·  CO-OP", "edition"), False, False, 0)
        header.pack_start(brand, False, False, 0)
        self.nav = {}
        group = None
        tabs = box(False, 2)
        tabs.set_valign(Gtk.Align.CENTER)
        for name, title in (("play", "PLAY"), ("paks", "EXTRA PAKS"), ("setup", "SETUP")):
            tab = Gtk.RadioButton.new_with_label_from_widget(group, title)
            group = group or tab
            tab.set_mode(False)
            styled(tab, "nav").connect("toggled", self.on_tab, name)
            self.nav[name] = tab
            tabs.pack_start(tab, False, False, 0)
        header.pack_end(tabs, False, False, 0)
        page.pack_start(header, False, False, 0)

        self.stack = Gtk.Stack(transition_type=Gtk.StackTransitionType.CROSSFADE, transition_duration=140)
        self.stack.connect("notify::visible-child-name", self.on_page)
        self.stack.add_named(self.build_play(), "play")
        self.stack.add_named(self.build_paks(), "paks")
        self.stack.add_named(self.build_setup(), "setup")
        page.pack_start(self.stack, True, True, 0)

        footer = box(False, 20)
        state = box(spacing=8)
        state.set_valign(Gtk.Align.CENTER)
        self.status = label("", "dim")
        self.status.set_ellipsize(Pango.EllipsizeMode.END)
        self.progress = Gtk.ProgressBar()
        state.pack_start(self.status, False, False, 0)
        state.pack_start(self.progress, False, False, 0)
        footer.pack_start(state, True, True, 0)
        self.action = styled(Gtk.Button(label="PLAY"), "play")
        self.action.connect("clicked", self.on_action)
        footer.pack_end(self.action, False, False, 0)
        page.pack_end(footer, False, False, 0)

    def build_play(self):
        view = box(spacing=16)
        cards = Gtk.Box(spacing=16, homogeneous=True)
        self.mode_buttons = {}
        group = None
        for mode, title, text, image in MODES:
            card = Gtk.RadioButton.new_from_widget(group)
            group = group or card
            card.set_mode(False)
            styled(card, "card")
            content = box(spacing=0)
            art = cover(self.asset(image), *CARD)
            picture = Gtk.Image.new_from_pixbuf(art) if art else Gtk.Box()
            picture.set_size_request(*CARD)
            content.pack_start(picture, False, False, 0)
            words = box(spacing=2, start=12, end=12, top=4, bottom=12)
            name = label(title, "card-title")
            name.set_size_request(-1, 42)  # the display font falls back for spaces and hyphens, which changes the height
            words.pack_start(name, False, False, 0)
            words.pack_start(label(text, "dim", wrap=True), False, False, 0)
            content.pack_start(words, False, False, 0)
            card.add(content)
            card.connect("toggled", self.on_mode)
            self.mode_buttons[mode] = card
            cards.pack_start(card, True, True, 0)
        view.pack_start(cards, False, False, 0)
        self.mode_buttons.get(self.options.get("mode"), self.mode_buttons["solo"]).set_active(True)

        self.details = Gtk.Stack()
        styled(self.details, "panel")
        self.details.add_named(label("In game: BATTLE  ›  Solo. Charon, Christmas, Nebula Storm, Conquest 3v3 and the "
                                     "original tutorial are under Legacy Episodes.", "dim"), "solo")
        online = box(False, 14)
        words = box(spacing=6)
        words.set_valign(Gtk.Align.CENTER)
        self.account_text = label("")
        words.pack_start(self.account_text, False, False, 0)
        self.account_note = label("", "dim")
        words.pack_start(self.account_note, False, False, 0)
        online.pack_start(words, True, True, 0)
        self.sign_in = Gtk.Button(valign=Gtk.Align.CENTER)
        self.sign_in.connect("clicked", self.on_sign_in)
        online.pack_end(self.sign_in, False, False, 0)
        self.manual = Gtk.Button(label="Enter code", valign=Gtk.Align.CENTER)
        self.manual.connect("clicked", self.on_manual_code)
        online.pack_end(self.manual, False, False, 0)
        discord = Gtk.Button(label="Community Discord", valign=Gtk.Align.CENTER)
        discord.connect("clicked", lambda *_: self.open_link(online_account.BACKEND + "/discord.html"))
        online.pack_end(discord, False, False, 0)
        self.details.add_named(online, "online")
        host = Gtk.Grid(column_spacing=14, row_spacing=10)
        self.bind = Gtk.ComboBoxText()
        for address in self.core.local_ipv4_addresses():
            self.bind.append(address.split()[0], address)
        self.bind.set_active(0)
        self.bind.set_active_id(self.options.get("bind_ip"))
        if self.bind.get_active() < 0:
            self.bind.set_active(0)
        self.split = Gtk.ComboBoxText()
        for total in range(2, 5):
            for mine in range(total, 0, -1):
                self.split.append("%d,%d" % (total, mine), "%d players, all together" % total if mine == total else
                                  "%d players: %d on your team, %d against" % (total, mine, total - mine))
        self.split.set_active_id("%s,%s" % (self.options.get("party_size", 2), self.options.get("host_team_size", 2)))
        for column, (title, widget) in enumerate((("Address guests connect to", self.bind), ("Human players", self.split))):
            host.attach(label(title, "dim"), column, 0, 1, 1)
            widget.set_hexpand(True)
            host.attach(widget, column, 1, 1, 1)
        host.attach(label("Experimental. Guests need TCP 8090 and UDP 7777; a VPN such as Tailscale avoids opening "
                          "router ports.", "dim"), 0, 2, 2, 1)
        self.details.add_named(host, "host")
        join = box(spacing=10)
        join.pack_start(label("Host IP address", "dim"), False, False, 0)
        self.host_ip = Gtk.Entry(text=self.options.get("host_ip", ""), placeholder_text="100.64.0.10")
        self.host_ip.connect("activate", self.on_action)
        join.pack_start(self.host_ip, False, False, 0)
        self.details.add_named(join, "join")
        view.pack_start(self.details, False, False, 0)
        return view

    def build_paks(self):
        view = styled(box(spacing=12), "panel")
        view.pack_start(label("EXTRA PAKS", "section"), False, False, 0)
        view.pack_start(label("Event maps and mods in spacegame/Content/BootstrapperPaks. Enabled paks load with "
                              "the patched game.", "dim"), False, False, 0)
        scroller = Gtk.ScrolledWindow(hscrollbar_policy=Gtk.PolicyType.NEVER)
        self.pak_list = Gtk.ListBox(selection_mode=Gtk.SelectionMode.NONE)
        scroller.add(self.pak_list)
        view.pack_start(scroller, True, True, 0)
        bottom = box(False, 12)
        self.safe_mode = Gtk.CheckButton(label="Safe mode: start without any extra paks")
        self.safe_mode.set_active(bool(self.options.get("safe_mode")))
        self.safe_mode.connect("toggled", lambda *_: self.save())
        bottom.pack_start(self.safe_mode, False, False, 0)
        folder = Gtk.Button(label="Open folder")
        folder.connect("clicked", self.open_paks)
        bottom.pack_end(folder, False, False, 0)
        view.pack_end(bottom, False, False, 0)
        return view

    def build_setup(self):
        view = styled(box(spacing=12), "panel")
        view.pack_start(label("GAME", "section"), False, False, 0)
        grid = Gtk.Grid(column_spacing=14, row_spacing=10)
        self.game_path = Gtk.Entry(editable=False, hexpand=True)
        browse = Gtk.Button(label="Browse…")
        browse.connect("clicked", self.on_browse)
        self.prefix_path = label("", "dim")
        self.prefix_path.set_ellipsize(Pango.EllipsizeMode.MIDDLE)
        self.proton = Gtk.ComboBoxText()
        self.proton.append("", "Automatic")
        protons = self.core.find_protons(self.roots)
        for path in protons:
            self.proton.append(path, os.path.basename(os.path.dirname(path)))
        self.proton.set_active_id(self.options.get("proton") if self.options.get("proton") in protons else "")
        self.proton.connect("changed", lambda *_: self.save())
        for row, (title, widget) in enumerate((("Game folder", self.game_path), ("Proton prefix", self.prefix_path),
                                               ("Proton", self.proton))):
            grid.attach(label(title, "dim"), 0, row, 1, 1)
            grid.attach(widget, 1, row, 1, 1)
        grid.attach(browse, 2, 0, 1, 1)
        view.pack_start(grid, False, False, 0)
        self.setup_note = label("", "dim", wrap=True)
        self.setup_note.set_max_width_chars(110)
        view.pack_start(self.setup_note, False, False, 0)
        bottom = box(False, 12)
        logs = Gtk.Button(label="Open logs")
        logs.connect("clicked", lambda *_: self.open_folder(self.core.STATE_DIR))
        self.restore = Gtk.Button(label="Restore original game files")
        self.restore.connect("clicked", self.on_restore)
        bottom.pack_end(self.restore, False, False, 0)
        bottom.pack_end(logs, False, False, 0)
        view.pack_end(bottom, False, False, 0)
        return view

    # ------------------------------------------------------------ state

    def refresh(self):
        ready = self.installed()
        self.game_path.set_text(self.game or "Not found. Choose the folder with Browse.")
        self.prefix_path.set_text(self.core.find_compatdata(self.lib, self.roots) if self.game else "Detected with the game")
        self.setup_note.set_text(
            "Installed. The original files are backed up inside the game folder." if ready else
            "Install patches the game and keeps a backup of every original file." if self.game else
            "Install Fractured Space from Steam first, then choose its folder (usually steamapps/common/Space).")
        self.restore.set_sensitive(ready and not self.busy)
        for name in ("play", "paks"):
            self.nav[name].set_sensitive(ready and not self.busy)
        self.nav["setup"].set_sensitive(not self.busy)
        self.stack.set_sensitive(not self.busy)
        self.action.set_label("PLAY" if ready else "INSTALL")
        self.action.set_sensitive(bool(self.game) and not self.busy)
        if not self.busy:
            self.progress.set_opacity(0)
            self.status.set_text("Ready" if ready else "Ready to install" if self.game else "Game folder needed")
        self.fill_paks()

    def fill_paks(self):
        for row in self.pak_list.get_children():
            self.pak_list.remove(row)
        items = bootstrapper_paks.list_paks(self.game, self.core.PATCH) if self.installed() else []
        for item in items:
            line = box(False, 12)
            line.pack_start(label(item["name"]), False, False, 0)
            note, tone = (("Duplicate: delete one copy", "bad") if item["duplicate"] else
                          ("Changed from the supplied version", "bad") if item["modified"] else
                          ("Included", "dim") if item["shipped"] else ("Added by you", "warn"))
            toggle = Gtk.Switch(active=item["enabled"], valign=Gtk.Align.CENTER, sensitive=not item["duplicate"])
            toggle.connect("notify::active", self.on_pak, item["name"])
            line.pack_end(toggle, False, False, 0)
            line.pack_end(label(note, tone), False, False, 0)
            self.pak_list.add(line)
        if not items:
            self.pak_list.add(label("No extra paks installed.", "dim"))
        self.pak_list.show_all()

    def mode(self):
        return next(name for name, button in self.mode_buttons.items() if button.get_active())

    def collect(self):
        party, mine = (self.split.get_active_id() or "2,2").split(",")
        self.options.update(mode=self.mode(), host_ip=self.host_ip.get_text().strip(),
                            bind_ip=self.bind.get_active_id() or "", party_size=int(party), host_team_size=int(mine),
                            safe_mode=self.safe_mode.get_active(), proton=self.proton.get_active_id() or "")
        if self.game:
            self.options["game_dir"] = self.game
        return dict(self.options)

    def save(self):
        self.core.save_settings(self.collect())

    def show_mode_options(self):
        self.details.set_visible_child_name(self.mode())

    # ------------------------------------------------------------ online account

    def stamp(self):
        try:
            return os.stat(self.account.path).st_mtime_ns
        except OSError:
            return 0

    def show_account(self, note=""):
        if self.account.token:
            self.account_text.set_text("Signed in as " + self.account.name if self.account.name else "Checking the sign-in…")
            self.sign_in.set_label("Sign out")
        else:
            self.account_text.set_text("Sign in with Discord to play on the community servers.")
            self.sign_in.set_label("Sign in with Discord")
        self.account_note.set_text(note or ("In game: BATTLE  ›  Online. Match times are arranged on the community Discord."
                                            if self.account.token else "Only your basic Discord profile is shared with the community server."))
        self.manual.set_visible(not self.account.token)

    def watch_sign_in(self):
        """The browser link is delivered to a second process, which stores it for this window."""
        if self.stamp() != self.account_stamp and not self.busy:
            self.account.load()
            self.account_stamp = self.stamp()
            self.show_account()
            if self.account.token and not self.account.name:
                self.mode_buttons["online"].set_active(True)
                self.window.present()
                self.verify_account()
        return True

    def verify_account(self):
        def run():
            note = ""
            try:
                note = str(self.account.check())
            except (online_account.SignInError, online_account.BackendError) as error:
                note = str(error).replace("\n", " ")
            GLib.idle_add(finish, note)

        def finish(note):
            self.account_stamp = self.stamp()
            self.show_account(note)
        threading.Thread(target=run, daemon=True).start()

    def on_sign_in(self, *_):
        if self.account.token:
            self.account.sign_out()
            self.account_stamp = self.stamp()
            self.show_account()
            return
        try:
            online_account.register_link_handler()
            self.account.begin()
        except OSError as error:
            self.message("Could not prepare the sign-in", str(error))
            return
        self.show_account("Finish signing in with your browser and allow it to open this launcher.")
        self.open_link(online_account.SIGN_IN_URL)

    def on_manual_code(self, *_):
        dialog = Gtk.MessageDialog(transient_for=self.window, modal=True, buttons=Gtk.ButtonsType.OK_CANCEL,
                                   text="Enter the sign-in code", title=self.core.APP,
                                   secondary_text="Use this if the browser cannot open the launcher. Get the code at\n"
                                                  + online_account.MANUAL_URL)
        entry = Gtk.Entry(visibility=False, activates_default=True)
        dialog.set_default_response(Gtk.ResponseType.OK)
        dialog.get_message_area().add(entry)
        dialog.show_all()
        accepted, code = dialog.run() == Gtk.ResponseType.OK, entry.get_text().strip()
        dialog.destroy()
        if not accepted:
            return
        if not online_account.valid_token(code):
            self.message("That is not a valid code", "Copy the whole code from the sign-in page.")
            return
        self.account.save(code)
        self.account_stamp = self.stamp()
        self.show_account()
        self.verify_account()

    def open_link(self, url):
        try:
            Gio.AppInfo.launch_default_for_uri(url, None)
        except GLib.Error as error:
            self.message("Could not open the browser", "%s\n%s" % (url, error.message))

    # ------------------------------------------------------------ events

    def on_tab(self, tab, name):
        if tab.get_active() and hasattr(self, "stack"):
            self.stack.set_visible_child_name(name)

    def on_page(self, *_):
        name = self.stack.get_visible_child_name()
        if name:
            self.nav[name].set_active(True)

    def on_mode(self, button):
        if button.get_active() and hasattr(self, "details"):
            self.show_mode_options()

    def on_pak(self, toggle, _, name):
        try:
            bootstrapper_paks.set_enabled(self.game, self.core.PATCH, name, toggle.get_active())
        except (OSError, ValueError) as error:
            self.message("Could not change " + name, str(error))
        GLib.idle_add(self.fill_paks)

    def on_browse(self, *_):
        dialog = Gtk.FileChooserNative.new("Choose the Fractured Space folder", self.window,
                                           Gtk.FileChooserAction.SELECT_FOLDER, "Choose", "Cancel")
        if self.game or self.roots:
            dialog.set_current_folder(self.game or os.path.join(self.roots[0], "steamapps", "common"))
        if dialog.run() == Gtk.ResponseType.ACCEPT:
            game = self.core.game_from_selection(dialog.get_filename())
            if game:
                self.game, self.lib = game, os.path.normpath(os.path.join(game, "..", ".."))
                self.save()
                self.refresh()
            else:
                self.message("That is not the Fractured Space folder",
                             "Choose the folder that contains Engine, launcher and spacegame.")
        dialog.destroy()

    def on_restore(self, *_):
        if self.message("Restore the original game files?",
                        "The patch is removed. Player profiles and paks you added are kept.", Gtk.ButtonsType.OK_CANCEL):
            self.work(lambda: self.core.restore_game(self.game), "Restoring the original files…", "setup")

    def on_action(self, *_):
        if self.busy or not self.game:
            return
        options = self.collect()
        self.core.save_settings(options)
        if self.installed() and options["mode"] == "online" and not self.account.token:
            self.on_sign_in()
            return
        if not self.installed():
            self.work(lambda: self.core.patch_game(self.game), "Installing…", "play")
        else:
            self.work(lambda: self.core.launch(options, self.report, self.approve), "Starting…", "play", playing=True)

    def work(self, task, text, page, playing=False):
        self.busy = True
        self.refresh()
        self.progress.set_opacity(1)
        self.status.set_text(text)
        self.progress.set_fraction(0.02)
        pulse = 0 if playing else GLib.timeout_add(90, lambda: self.progress.pulse() or True)

        def run():
            error = None
            try:
                task()
            except (self.core.LaunchError, OSError, ValueError) as problem:
                error = str(problem)
                self.core.log("ERROR: " + error)
            except Exception as problem:  # keep the window usable and report the bug
                error = "Unexpected error: %r" % problem
                self.core.log("ERROR: " + error)
            GLib.idle_add(done, error)

        def done(error):
            if pulse:
                GLib.source_remove(pulse)
            self.busy = False
            self.account.load()
            self.account_stamp = self.stamp()
            self.show_account()
            self.refresh()
            self.window.present()
            self.stack.set_visible_child_name(page if self.installed() else "setup")
            if error:
                self.message("Something needs your attention", error)
        threading.Thread(target=run, daemon=True).start()

    def report(self, percent, text):
        def show():
            self.progress.set_fraction(percent / 100)
            self.status.set_text(text)
            if percent >= 100:
                self.window.iconify()
        GLib.idle_add(show)

    def approve(self, peer, team):
        """Called from the co-op admission thread; the answer comes from the UI thread."""
        answered, answer = threading.Event(), []

        def ask():
            answer.append(self.message("%s wants to join" % peer, "They will play on team %d." % team,
                                       Gtk.ButtonsType.YES_NO))
            answered.set()
        GLib.idle_add(ask)
        answered.wait()
        return answer[0]

    def message(self, title, text, buttons=Gtk.ButtonsType.CLOSE):
        dialog = Gtk.MessageDialog(transient_for=self.window, modal=True, buttons=buttons, text=title,
                                   secondary_text=text, title=self.core.APP)
        answer = dialog.run()
        dialog.destroy()
        return answer in (Gtk.ResponseType.OK, Gtk.ResponseType.YES)

    def open_folder(self, path):
        try:
            os.makedirs(path, exist_ok=True)
            Gio.AppInfo.launch_default_for_uri(GLib.filename_to_uri(path), None)
        except (GLib.Error, OSError) as error:
            self.message("Could not open the folder", "%s\n%s" % (path, error))

    def open_paks(self, *_):
        self.open_folder(bootstrapper_paks.folder_path(self.game))

    def on_close(self, *_):
        if self.busy:
            self.message("Fractured Space is still running", "Close the game first.")
            return True
        self.save()
        Gtk.main_quit()
        return False


def run(core, options):
    GLib.set_prgname("fractured-space-offline")
    lock = core.window_lock()
    if lock is None:
        core.show_error("The launcher is already open.")
        return 1
    Launcher(core, options)
    Gtk.main()
    lock.close()
    return 0
