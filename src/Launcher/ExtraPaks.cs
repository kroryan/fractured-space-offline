// Extra paks in spacegame\Content\BootstrapperPaks, adapted from Tigerhacker/fractured-bootstrapper
// v2.1.2 (views/js/bootstrapper-paks.js). The patched client and server mount every *.pak there;
// the stock game never reads it. A pak is turned off by renaming it to *.pak.disabled.
using System;
using System.Collections.Generic;
using System.IO;
using System.Linq;

static class ExtraPaks
{
    public const string SafeModeArg = "-NoBootstrapperPaks";
    const string Off = ".disabled";

    public class Item { public string Name, Path; public bool Enabled, Included, Duplicate; }

    public static string Folder(string game) { return Path.Combine(game, @"spacegame\Content\BootstrapperPaks"); }

    static string Episode(string name)
    {
        switch (name.ToLowerInvariant())
        {
            case "event_charon.pak": return "charon";
            case "event_christmas.pak": return "xmas";
            default: return null;
        }
    }

    public static List<Item> List(string game)
    {
        string folder = Folder(game);
        var items = new List<Item>();
        if (!Directory.Exists(folder)) return items;
        foreach (string path in Directory.GetFiles(folder, "*", SearchOption.AllDirectories))
        {
            bool on = path.EndsWith(".pak", StringComparison.OrdinalIgnoreCase);
            if (!on && !path.EndsWith(".pak" + Off, StringComparison.OrdinalIgnoreCase)) continue;
            string name = path.Substring(folder.Length + 1);
            if (!on) name = name.Substring(0, name.Length - Off.Length);
            items.Add(new Item { Name = name, Path = path, Enabled = on, Included = Episode(name) != null });
        }
        foreach (Item item in items)
            item.Duplicate = items.Count(other => other.Name.Equals(item.Name, StringComparison.OrdinalIgnoreCase)) > 1;
        return items.OrderBy(item => item.Name, StringComparer.OrdinalIgnoreCase).ToList();
    }

    public static void SetEnabled(Item item, bool enabled)
    {
        if (item.Enabled == enabled) return;
        File.Move(item.Path, enabled ? item.Path.Substring(0, item.Path.Length - Off.Length) : item.Path + Off);
    }

    // Episode IDs for the game's Legacy page. fog, oldtutorial and solo3v3 only use stock content.
    public static string[] EventEpisodes(string game, bool safeMode)
    {
        var ids = new List<string> { "fog", "oldtutorial", "solo3v3" };
        if (!safeMode)
            ids.AddRange(List(game).Where(item => item.Enabled && !item.Duplicate && Episode(item.Name) != null)
                .Select(item => Episode(item.Name)));
        return ids.ToArray();
    }
}
