#!/usr/bin/env python3
"""Builds the Linux release files in dist/: .deb (needs dpkg-deb), .tar.gz and AppImage.

The .tar.gz is for other distributions and the Steam Deck: extract it anywhere and run
install.sh, which installs for the current user only (no root, nothing outside $HOME).
"""
import os
import re
import shutil
import subprocess
import tarfile

import build_appimage as base

NAME = "fractured-space-offline"
VERSION = re.search(r'AppVersion = "([^"]+)"', open(os.path.join(base.ROOT, "src/Installer/Installer.cs"),
                                                 encoding="utf-8").read()).group(1)
CONTROL = """Package: {name}
Version: {version}
Section: games
Priority: optional
Architecture: all
Depends: python3 (>= 3.7), python3-gi, gir1.2-gtk-3.0
Recommends: x11-xserver-utils
Installed-Size: {size}
Maintainer: kroryan <kroryan@users.noreply.github.com>
Homepage: https://github.com/kroryan/fractured-space-offline
Description: Play Fractured Space offline and on community servers
 Launcher and local server for the discontinued game Fractured Space.
 Finds the Steam installation and its Proton prefix, applies the community
 patch with backups of the original files, and runs matches against bots,
 co-op with friends or online play on the community servers. Requires the game from Steam.
"""


def write(path, text, mode=0o644):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "w", encoding="utf-8", newline="\n") as fh:
        fh.write(text)
    os.chmod(path, mode)


def tree(root):
    """Package layout below a prefix: bin/, share/applications, share/icons and the program folder."""
    shutil.rmtree(root, ignore_errors=True)
    base.stage(os.path.join(root, "share", NAME))
    icon = os.path.join(root, "share/icons/hicolor/256x256/apps", NAME + ".png")
    os.makedirs(os.path.dirname(icon))
    with open(icon, "wb") as fh:
        fh.write(base.png_from_ico(os.path.join(base.ROOT, "assets", "app.ico")))
    desktop = open(os.path.join(base.LINUX, NAME + ".desktop"), encoding="utf-8").read()
    write(os.path.join(root, "share/applications", NAME + ".desktop"), desktop.replace("Exec=AppRun", "Exec=" + NAME))
    write(os.path.join(root, "bin", NAME), LAUNCH, 0o755)
    for folder, _, files in os.walk(root):
        os.chmod(folder, 0o755)
        for name in files:
            path = os.path.join(folder, name)
            if folder != os.path.join(root, "bin"):
                os.chmod(path, 0o644)


LAUNCH = """#!/bin/sh
# Works from /usr and from ~/.local: the program folder is beside this bin directory.
here="$(dirname "$(readlink -f "$0")")"
export FSO_DATA_DIR="$here/../share/fractured-space-offline"
exec python3 "$FSO_DATA_DIR/fso_linux.py" "$@"
"""

INSTALL = """#!/bin/sh
# Installs Fractured Space Offline for the current user. Uninstall with: ./install.sh --uninstall
set -e
cd "$(dirname "$(readlink -f "$0")")"
prefix="${PREFIX:-$HOME/.local}"
name=fractured-space-offline
apps="$prefix/share/applications"
remove() {
    rm -rf "$prefix/share/$name/patch" "$prefix/share/$name/__pycache__"
    for file in fso_linux.py launcher_gtk.py bootstrapper_paks.py online_account.py profile_store.py proton_support.py responses.json \\
                spserver-wrapper.exe LICENSE NOTICE.md; do rm -f "$prefix/share/$name/$file"; done
    rm -f "$prefix/bin/$name" "$apps/$name.desktop" "$apps/$name-sign-in.desktop" "$prefix/share/$name/open-sign-in-link" "$prefix/share/icons/hicolor/256x256/apps/$name.png"
}
if [ "$1" = "--uninstall" ]; then
    remove
    echo "Removed. Your profiles in $prefix/share/$name are kept."
    exit 0
fi
command -v python3 >/dev/null || { echo "Python 3 is required." >&2; exit 1; }
remove
mkdir -p "$prefix"
cp -r files/. "$prefix/"
sed -i "s|^Exec=.*|Exec=\\"$prefix/bin/$name\\"|" "$apps/$name.desktop"
command -v update-desktop-database >/dev/null && update-desktop-database "$apps" >/dev/null 2>&1 || true
echo "Installed. Open \\"Fractured Space Offline\\" from your applications menu, or run $prefix/bin/$name"
"""


def build_deb():
    if not shutil.which("dpkg-deb"):
        print("dpkg-deb not found: skipping the .deb")
        return
    root = os.path.join(base.OBJ, "deb")
    shutil.rmtree(root, ignore_errors=True)
    tree(os.path.join(root, "usr"))
    write(os.path.join(root, "usr/share/doc", NAME, "copyright"),
          open(os.path.join(base.ROOT, "NOTICE.md"), encoding="utf-8").read() + "\nProject license: GPL-3.0. See /usr/share/%s/LICENSE.\n" % NAME)
    size = sum(os.path.getsize(os.path.join(d, f)) for d, _, fs in os.walk(root) for f in fs) // 1024
    write(os.path.join(root, "DEBIAN/control"), CONTROL.format(name=NAME, version=VERSION, size=size))
    # Python writes its cache beside the modules; dpkg does not know those files.
    write(os.path.join(root, "DEBIAN/prerm"), "#!/bin/sh\nset -e\nrm -rf /usr/share/%s/__pycache__\n" % NAME, 0o755)
    for folder, _, _ in os.walk(root):
        os.chmod(folder, 0o755)
    out = os.path.join(base.DIST, "%s_%s_all.deb" % (NAME, VERSION))
    subprocess.run(["dpkg-deb", "--root-owner-group", "-Zxz", "-z3", "--build", root, out], check=True)


def build_tar():
    top = "%s-%s" % (NAME, VERSION)
    root = os.path.join(base.OBJ, "tar", top)
    shutil.rmtree(root, ignore_errors=True)
    tree(os.path.join(root, "files"))
    write(os.path.join(root, "install.sh"), INSTALL, 0o755)

    def owner(info):
        info.uid = info.gid = 0
        info.uname = info.gname = "root"
        return info
    with tarfile.open(os.path.join(base.DIST, top + "-linux.tar.gz"), "w:gz", compresslevel=6) as archive:
        archive.add(root, top, filter=owner)


if __name__ == "__main__":
    os.makedirs(base.DIST, exist_ok=True)
    build_deb()
    build_tar()
    base.main()
