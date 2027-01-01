#!/bin/bash
# Builds every release file on Linux: the Windows installer (.exe), .deb, .tar.gz and AppImage.
#   ./build.sh --fetch-tools   once: portable .NET SDK, LLVM-MinGW and reference assemblies in obj/tools
#   ./build.sh                 everything      ./build.sh --linux   only the Linux packages
# The Linux packages need the co-op server wrapper, so the .NET SDK is always required.
set -euo pipefail
cd "$(dirname "$(readlink -f "$0")")"
ROOT=$PWD; OBJ=$ROOT/obj; DIST=$ROOT/dist; T=${FSO_TOOLS:-$OBJ/tools}
mkdir -p "$OBJ" "$DIST"

if [ "${1:-}" = "--fetch-tools" ]; then
    mkdir -p "$T"/{dotnet,mingw,ref}
    curl -fsSL https://dot.net/v1/dotnet-install.sh -o "$T/dotnet-install.sh"
    bash "$T/dotnet-install.sh" --channel 8.0 --install-dir "$T/dotnet" --no-path
    curl -fsSL https://github.com/mstorsjo/llvm-mingw/releases/download/20261215/llvm-mingw-20261215-ucrt-ubuntu-22.04-x86_64.tar.xz |
        tar xJ -C "$T/mingw" --strip-components=1
    curl -fsSL -o "$T/ref.zip" https://www.nuget.org/api/v2/package/Microsoft.NETFramework.ReferenceAssemblies.net48/1.0.3
    python3 -m zipfile -e "$T/ref.zip" "$T/ref"
    exit 0
fi

REF=$T/ref/build/.NETFramework/v4.8
CSC_DLL=$(ls "$T"/dotnet/sdk/*/Roslyn/bincore/csc.dll 2>/dev/null | tail -1 || true)
[ -n "$CSC_DLL" ] && [ -d "$REF" ] || { echo "Build tools missing. Run: ./build.sh --fetch-tools" >&2; exit 1; }
csc() {  # same compiler settings as build.ps1 (C# 5, .NET Framework 4)
    local refs=() name
    for name in mscorlib System System.Core System.Drawing System.Windows.Forms System.Web.Extensions System.Web \
                System.IO.Compression System.IO.Compression.FileSystem Microsoft.CSharp System.Security; do refs+=("-r:$REF/$name.dll"); done
    "$T/dotnet/dotnet" "$CSC_DLL" -nologo -noconfig -nostdlib -langversion:5 -optimize+ "${refs[@]}" "$@"
}

csc -target:exe "-out:$OBJ/spserver-wrapper.exe" src/ServerWrapper/ServerWrapper.cs

if [ "${1:-}" != "--linux" ]; then
    # In-game DirectX 11 F1 menu
    O=$OBJ/overlay; TP=src/Overlay/third_party; mkdir -p "$O"
    CC=$T/mingw/bin/x86_64-w64-mingw32-clang; DEFS="-O2 -D_CRT_SECURE_NO_WARNINGS -DWIN32_LEAN_AND_MEAN -w -fms-extensions -I$O/include"
    # MSVC-only conveniences: header names in another case, implicit narrowing.
    mkdir -p "$O/include"; echo '#include <xinput.h>' > "$O/include/XInput.h"; echo '#include <windows.h>' > "$O/include/Windows.h"
    for f in $TP/minhook/src/{buffer,hook,trampoline}.c $TP/minhook/src/hde/hde64.c; do
        $CC $DEFS -I$TP/minhook/include -c "$f" -o "$O/$(basename "$f").o" & done
    for f in $TP/imgui/*.cpp $TP/kiero/kiero.cpp src/Overlay/fso_menu.cpp; do
        $CC++ $DEFS -std=c++17 -Wno-c++11-narrowing -I$TP -I$TP/imgui -Isrc/Overlay -c "$f" -o "$O/$(basename "$f").o" & done
    for job in $(jobs -p); do wait "$job"; done
    $CC++ -shared -static -s -o "$OBJ/fso_offline_menu.dll" "$O"/*.o -lgdi32 -ld3d11 -ldxgi -ld3dcompiler -lwinhttp -limm32 -lxinput9_1_0

    sha256sum "patch/Fractured Space.exe" | cut -d' ' -f1 | tr -d '\n' > "$OBJ/game-exe.sha256"
    csc -target:winexe -platform:x64 "-out:$OBJ/launcher.exe" -win32icon:assets/app.ico \
        "-resource:$OBJ/game-exe.sha256,game-exe.sha256" \
        src/Launcher/{OfflineLauncher,CoopAdmission,UdpRelay,ProfileStore,MatchRecorder,OverlayLoader,TrainerBridge,LauncherWindow,ExtraPaks,SteamPresence,OnlineAccount}.cs
    rm -f "$OBJ/trainer.zip"
    (cd src/Trainer && python3 -m zipfile -c "$OBJ/trainer.zip" *)
    resources=()
    for f in patch/*; do resources+=("-resource:$f,patch/$(basename "$f")"); done
    csc -target:winexe "-out:$DIST/FracturedSpaceOfflineSetup.exe" -win32icon:assets/app.ico "${resources[@]}" \
        "-resource:$OBJ/launcher.exe,launcher.exe" "-resource:$OBJ/fso_offline_menu.dll,fso_offline_menu.dll" \
        "-resource:$OBJ/trainer.zip,trainer.zip" "-resource:$OBJ/spserver-wrapper.exe,spserver-wrapper.exe" \
        -resource:server/responses.json,responses.json -resource:LICENSE,LICENSE -resource:NOTICE.md,NOTICE.md \
        -resource:$TP/LICENSES.md,overlay-licenses.md -resource:$TP/minhook/LICENSE.txt,minhook-license.txt \
        -resource:src/Launcher/README.txt,README.txt src/Installer/Installer.cs
fi

python3 linux/build_packages.py
ls -la "$DIST"
