// Shows the game as running in Steam ("Playing Fractured Space", playtime), as upstream v2.1.2 does.
// The game never calls SteamAPI_Init, so the launcher does it for app 310380 with the game's own
// steam_api64.dll while the game is open. Without Steam, or signed out, the game runs as before.
using System;
using System.IO;
using System.Linq;
using System.Runtime.InteropServices;

sealed class SteamPresence : IDisposable
{
    [DllImport("kernel32.dll", CharSet = CharSet.Unicode, SetLastError = true)] static extern IntPtr LoadLibraryW(string path);
    // Resolved by base name to the module loaded above.
    [DllImport("steam_api64.dll", CallingConvention = CallingConvention.Cdecl)]
    [return: MarshalAs(UnmanagedType.I1)] static extern bool SteamAPI_Init();
    [DllImport("steam_api64.dll", CallingConvention = CallingConvention.Cdecl)] static extern void SteamAPI_Shutdown();
    bool registered;

    public static SteamPresence Start(string game, Action<string> log)
    {
        var presence = new SteamPresence();
        try
        {
            string root = Path.Combine(game, @"Engine\Binaries\ThirdParty\Steamworks");
            string dll = Directory.GetFiles(root, "steam_api64.dll", SearchOption.AllDirectories)
                .OrderByDescending(p => p, StringComparer.OrdinalIgnoreCase).FirstOrDefault();
            if (dll == null || LoadLibraryW(dll) == IntPtr.Zero) { log("Steam presence: steam_api64.dll unavailable"); return presence; }
            Environment.SetEnvironmentVariable("SteamAppId", "310380");
            Environment.SetEnvironmentVariable("SteamGameId", "310380");
            presence.registered = SteamAPI_Init();
            log("Steam presence: " + (presence.registered ? "registered" : "Steam is not running or not signed in"));
        }
        catch (Exception error) { log("Steam presence: " + error.Message); }
        return presence;
    }

    public void Dispose()
    {
        if (!registered) return;
        registered = false;
        try { SteamAPI_Shutdown(); } catch { }
    }
}
