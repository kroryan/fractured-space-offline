FRACTURED SPACE BOOTSTRAPPER OFFLINE
====================================
https://github.com/kroryan/fractured-space-offline

How to play
-----------
Open "Fractured Space Bootstrapper Offline" (Start menu, desktop or search).
- Starts a built-in local server (Fireline emulator) on a free localhost port
- Launches the game against it (no Discord, no internet), in windowed
  fullscreen at your screen resolution
- When you close the game, the launcher exits too

To play against bots: Battle -> Solo. Event maps are under Legacy Episodes.

"Extra paks" lists the event maps and any mods in
spacegame\Content\BootstrapperPaks. Safe mode starts the game without them.

To play on the community servers, choose Online and sign in with Discord.
The F1 menu is not available there. Offline progress stays separate.

To host co-op, select the host mode and choose the total number of human players
and how many humans should be on your team. Approved guests are assigned to the
remaining team slots. Guests select Join and enter the host's VPN or LAN address.

Limitations
-----------
- The account is a recorded one from the official servers (not your online progress).
- Personal combat statistics start empty. New result events are recorded per player; inventory and level 68 stay unlocked.
- On Windows, F1 opens the in-game DirectX 11 menu. Combat controls require a local match and are unavailable to guests.
- Store, purchases and official online matchmaking do not work.
- Co-op uses the local dedicated-server wrapper and requires TCP 8090 and UDP
  7777 between players. Team assignment is sent with the Unreal join URL; the
  game may override it and has not been validated with two live clients.

Files
-----
FracturedSpaceBootstrapperOffline.exe  launcher + local server
responses.json                         recorded official server responses
gamepath.txt                           game folder chosen in the installer
requests.log                           requests made by the game (useful if something fails)
uninstall.exe                          uninstaller (also in Settings > Apps)

