"""Extra paks in spacegame/Content/BootstrapperPaks.

Adapted from Tigerhacker/fractured-bootstrapper v2.1.2 (views/js/bootstrapper-paks.js).
The patched client and server mount every *.pak in this folder; the stock game never
reads it. A pak is turned off by renaming it to *.pak.disabled, because the engine
searches the folder recursively. -NoBootstrapperPaks (safe mode) skips the folder.
"""
import hashlib
import os

from proton_support import case_path

FOLDER = 'spacegame/Content/BootstrapperPaks'
DISABLED = '.disabled'
SAFE_MODE_ARG = '-NoBootstrapperPaks'
EVENT_EPISODES = {'event_charon.pak': 'charon', 'event_christmas.pak': 'xmas'}
# These episodes use stock content only, so safe mode does not remove them.
STOCK_EPISODES = ('fog', 'oldtutorial', 'solo3v3')


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, 'rb') as stream:
        for chunk in iter(lambda: stream.read(1 << 20), b''):
            digest.update(chunk)
    return digest.hexdigest()


def folder_path(game):
    """The folder on disk, or where it would be created beside the game's own Content folders."""
    existing = case_path(os.path.join(game, FOLDER))
    if existing:
        return existing
    content = case_path(os.path.join(game, 'spacegame/Content'))
    return os.path.join(content, 'BootstrapperPaks') if content else None


def shipped(manifest):
    return {dest[len(FOLDER) + 1:].lower(): sha for _, dest, sha in manifest if dest.startswith(FOLDER + '/')}


def list_paks(game, manifest):
    folder, known, items = folder_path(game), shipped(manifest), []
    for base, _, names in os.walk(folder or ''):
        for entry in names:
            lower = entry.lower()
            if not lower.endswith(('.pak', '.pak' + DISABLED)):
                continue
            path = os.path.join(base, entry)
            enabled = lower.endswith('.pak')
            name = os.path.relpath(path, folder)
            name = name if enabled else name[:-len(DISABLED)]
            expected = known.get(name.lower())
            items.append({'name': name, 'path': path, 'enabled': enabled, 'shipped': bool(expected),
                          'modified': bool(expected) and sha256_file(path) != expected})
    names = [item['name'].lower() for item in items]
    for item in items:
        item['duplicate'] = names.count(item['name'].lower()) > 1
    return sorted(items, key=lambda item: (item['name'].lower(), not item['enabled']))


def set_enabled(game, manifest, name, enabled):
    """Rename a listed pak. Names come from list_paks, so nothing outside the folder is touched."""
    matches = [item for item in list_paks(game, manifest) if item['name'].lower() == name.lower()]
    if not matches:
        raise ValueError('Not an installed extra pak: ' + name)
    if len(matches) > 1:
        raise ValueError('Both %s and its disabled copy exist. Delete one first.' % name)
    item = matches[0]
    if item['enabled'] != enabled:
        target = item['path'][:-len(DISABLED)] if enabled else item['path'] + DISABLED
        os.rename(item['path'], target)


def install_path(dest):
    """Keep a pak the player disabled disabled when the patch is applied again."""
    off = dest + DISABLED
    return off if dest.lower().endswith('.pak') and not os.path.exists(dest) and os.path.exists(off) else dest


def event_episodes(game, manifest, safe_mode=False):
    """Episode IDs for the game's Legacy page. A missing or disabled pak never leaves a dead tile."""
    found = set(STOCK_EPISODES)
    if not safe_mode:
        for item in list_paks(game, manifest):
            episode = EVENT_EPISODES.get(item['name'].lower())
            if episode and item['enabled'] and not item['duplicate']:
                found.add(episode)
    return sorted(found)
