"""Install, upgrade, extra paks and restore on a fixture game folder; no Steam needed."""
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'linux'))
import bootstrapper_paks as paks
import fso_linux as core

WIN64 = 'spacegame/Binaries/Win64/'
PAK_DIR = paks.FOLDER + '/'
STOCK_SERVER = b'S' * (core.WRAPPER_MAX_SIZE + 1)
NEW_SERVER = b'P' * (core.WRAPPER_MAX_SIZE + 1)


class InstallTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        root = Path(temp.name)
        self.game = root / 'steamapps/common/Space'
        data = root / 'data'
        for folder in ('Engine', 'launcher', WIN64, 'spacegame/Content/Paks'):
            (self.game / folder).mkdir(parents=True)
        (self.game / WIN64 / 'spserver.exe').write_bytes(STOCK_SERVER)
        (self.game / WIN64 / 'Fractured Space.exe').write_bytes(b'stock game')
        (data / 'patch').mkdir(parents=True)
        (data / 'spserver-wrapper.exe').write_bytes(b'wrapper')
        manifest = []
        for name, rel, content in (('spserver.exe', WIN64 + 'spserver.exe', NEW_SERVER),
                                   ('Fractured Space.exe', WIN64 + 'Fractured Space.exe', b'patched game'),
                                   ('Event_Charon.pak', PAK_DIR + 'Event_Charon.pak', b'charon')):
            (data / 'patch' / name).write_bytes(content)
            manifest.append((name, rel, hashlib.sha256(content).hexdigest()))
        patcher = mock.patch.multiple(core, DATA_DIR=str(data), PATCH_DIR=str(data / 'patch'), PATCH=manifest,
                                      STATE_DIR=str(root / 'state'), log=lambda message: None,
                                      game_running=lambda: False)
        patcher.start()
        self.addCleanup(patcher.stop)
        self.manifest, self.data = manifest, data

    def files(self):
        return {str(p.relative_to(self.game)): p.read_bytes() for p in self.game.rglob('*') if p.is_file()}

    def patch(self):
        core.patch_game(str(self.game))

    def test_install_then_restore_returns_the_original_folder(self):
        before = self.files()
        self.patch()
        self.patch()
        win64 = self.game / WIN64
        self.assertEqual((win64 / 'spserver.exe').read_bytes(), b'wrapper')
        self.assertEqual((win64 / 'spserver_original.exe').read_bytes(), NEW_SERVER)
        core.restore_game(str(self.game))
        self.assertEqual(self.files(), before)
        self.assertFalse((self.game / paks.FOLDER).exists())

    def test_upgrade_from_stock_server_behind_wrapper(self):
        # 1.5.0 kept the unpatched server behind the wrapper.
        win64 = self.game / WIN64
        backup = self.game / core.BACKUP_DIR / WIN64
        backup.mkdir(parents=True)
        for target in (backup / 'spserver.exe', win64 / 'spserver_original.exe'):
            target.write_bytes(STOCK_SERVER)
        (win64 / 'spserver.exe').write_bytes(b'older wrapper')
        self.patch()
        self.assertEqual((win64 / 'spserver_original.exe').read_bytes(), NEW_SERVER)
        self.assertEqual((win64 / 'spserver.exe').read_bytes(), b'wrapper')
        self.assertEqual((backup / 'spserver.exe').read_bytes(), STOCK_SERVER)

    def test_steam_verify_is_repaired_without_losing_the_backup(self):
        self.patch()
        (self.game / WIN64 / 'spserver.exe').write_bytes(STOCK_SERVER)
        (self.game / WIN64 / 'Fractured Space.exe').write_bytes(b'stock game')
        self.patch()
        self.assertEqual((self.game / WIN64 / 'spserver.exe').read_bytes(), b'wrapper')
        self.assertEqual((self.game / core.BACKUP_DIR / WIN64 / 'Fractured Space.exe').read_bytes(), b'stock game')

    def test_wrapper_never_becomes_the_server(self):
        (self.game / WIN64 / 'spserver.exe').write_bytes(b'wrapper')
        with self.assertRaisesRegex(core.LaunchError, 'dedicated server is missing'):
            self.patch()

    def test_disabled_pak_stays_disabled_and_player_paks_survive_restore(self):
        self.patch()
        game = str(self.game)
        paks.set_enabled(game, self.manifest, 'Event_Charon.pak', False)
        self.patch()
        self.assertEqual([(p['name'], p['enabled'], p['shipped']) for p in paks.list_paks(game, self.manifest)],
                         [('Event_Charon.pak', False, True)])
        self.assertEqual(paks.event_episodes(game, self.manifest), ['fog', 'oldtutorial', 'solo3v3'])
        paks.set_enabled(game, self.manifest, 'Event_Charon.pak', True)
        self.assertIn('charon', paks.event_episodes(game, self.manifest))
        self.assertNotIn('charon', paks.event_episodes(game, self.manifest, safe_mode=True))
        with self.assertRaises(ValueError):
            paks.set_enabled(game, self.manifest, '../Paks/BP.pak', False)
        (self.game / paks.FOLDER / 'MyMod_P.pak').write_bytes(b'mod')
        core.restore_game(game)
        self.assertEqual(os.listdir(self.game / paks.FOLDER), ['MyMod_P.pak'])

    def test_missing_game_folder_is_never_created(self):
        with mock.patch.object(core, 'PATCH', self.manifest + [('x', 'spacegame/Content/Missing/x', '0')]):
            with self.assertRaisesRegex(core.LaunchError, 'folder is missing'):
                self.patch()
        self.assertFalse((self.game / 'spacegame/Content/Missing').exists())
        self.assertEqual((self.game / WIN64 / 'Fractured Space.exe').read_bytes(), b'stock game')

    def test_folder_selection_and_prefix(self):
        library = self.game.parents[1]
        for picked in (self.game, self.game / WIN64, library.parent, library):
            self.assertEqual(core.game_from_selection(str(picked)), str(self.game))
        self.assertIsNone(core.game_from_selection(str(self.data)))
        self.assertEqual(core.find_compatdata(str(library), []), str(library / 'compatdata/310380'))


class PersonalIdentityTests(unittest.TestCase):
    """A personal identity asks for its account objects under ids that were never recorded."""
    PLAYER = 'b7640d7b-231d-4a5d-8f39-e6bbb9b7aa82'
    OBJECT = 'bdcbc6a5-bdf5-3a27-8ba9-462914f791c8'

    def test_account_objects_are_found_under_personal_ids(self):
        with tempfile.TemporaryDirectory() as temp, mock.patch.multiple(
                core, STATE_DIR=temp, RESPONSES=str(ROOT / 'server/responses.json'), ACTIVE_IDENTITY=self.PLAYER):
            core.load_responses()
            _, body = core.recorded_response('POST', 'o/_identities/%s/licenses' % self.PLAYER)
            self.assertEqual(len(json.loads(body)['licenses']), 1237)
            for kind in ('player_info', 'crew_meta', 'player_medals', 'player_status', 'player_data'):
                _, body = core.recorded_response('GET', 'o/%s/%s' % (kind, self.OBJECT))
                self.assertEqual(json.loads(body)['_id'], self.OBJECT, kind)
            self.assertIsNone(core.recorded_response('GET', 'o/unknown/' + self.OBJECT))
            self.assertIsNone(core.recorded_response('GET', 'presence/connect'))


if __name__ == '__main__':
    unittest.main()
