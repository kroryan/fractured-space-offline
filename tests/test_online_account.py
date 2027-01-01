"""Online sign-in and session isolation; the community backend is never contacted."""
import os
from pathlib import Path
import shutil
import stat
import subprocess
import sys
import tempfile
import time
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'linux'))
import fso_linux as core
import online_account as online

LINK = 'fracturedspace://auth/discord/abc.DEF-1%3D'


class AccountTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = temp.name
        self.account = online.Account(self.folder)

    def test_links(self):
        self.assertEqual(online.token_from_link(LINK), 'abc.DEF-1=')
        for bad in ('fracturedspace://auth/discord/a%20-flhost=x', 'fracturedspace://auth/discord/-flhost', 'x',
                    'fracturedspace://auth/other/abc', 'fracturedspace://auth/discord/a%22b', 'https://auth/discord/abc', None):
            self.assertIsNone(online.token_from_link(bad), bad)

    def test_only_a_requested_sign_in_is_accepted_once(self):
        self.assertFalse(self.account.accept_link(LINK))
        self.account.begin()
        self.assertTrue(self.account.accept_link(LINK))
        self.assertFalse(self.account.accept_link(LINK.replace('abc', 'other')))
        self.assertEqual(online.Account(self.folder).token, 'abc.DEF-1=')
        self.account.begin()
        old = time.time() - online.PENDING_SECONDS - 1
        os.utime(self.account.pending, (old, old))
        self.assertFalse(self.account.accept_link(LINK))

    def test_account_file_is_private(self):
        self.account.save('token', 'Player')
        self.assertEqual(stat.S_IMODE(os.stat(self.account.path).st_mode), 0o600)

    def check(self, status, body):
        self.account.save('token')
        with mock.patch.object(online, 'request_check', return_value=(status, body)):
            return self.account.check()

    def test_backend_answers(self):
        self.assertEqual(self.check(200, '{"username": "Player", "token": "renewed", "message": "Hi"}'), 'Hi')
        self.assertEqual((self.account.name, self.account.token), ('Player', 'renewed'))
        for status, body in ((500, 'oops'), (200, '[]'), (200, '{"username": "P", "token": "a b"}')):
            with self.assertRaises(online.BackendError):
                self.check(status, body)
            self.assertEqual(self.account.token, 'token')  # a server problem does not sign the player out
        with self.assertRaises(online.SignInError):
            self.check(401, '{}')
        self.assertEqual(online.Account(self.folder).token, '')


@unittest.skipUnless(shutil.which('xdg-open') and shutil.which('xdg-mime'), 'xdg-utils is not installed')
class LinkHandlerTests(unittest.TestCase):
    def deliver(self, program):
        """Register the handler and open a link the way browsers do on a desktop xdg-open does not know."""
        with tempfile.TemporaryDirectory() as temp:
            path = os.path.join(temp, program)
            os.makedirs(os.path.dirname(path), exist_ok=True)
            with open(path, 'w') as stream:
                stream.write('#!/bin/sh\nprintf "%s" "$1" > "' + temp + '/received"\n')
            os.chmod(path, 0o755)
            env = {'PATH': os.environ['PATH'], 'HOME': temp, 'XDG_DATA_HOME': temp + '/data', 'XDG_CONFIG_HOME': temp + '/config',
                   'XDG_CURRENT_DESKTOP': 'COSMIC', 'BROWSER': 'true', 'DISPLAY': ':none'}
            os.mkdir(temp + '/config')
            with mock.patch.dict(os.environ, env, clear=True), \
                    mock.patch.object(online, 'program_command', return_value=[path]):
                online.register_link_handler()
                subprocess.run(['xdg-open', LINK], env=env, timeout=20, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
            try:
                with open(temp + '/received') as stream:
                    return stream.read()
            except FileNotFoundError:
                return None

    def test_generic_xdg_open_reaches_the_launcher(self):
        self.assertEqual(self.deliver('bin/launcher'), LINK)
        self.assertEqual(self.deliver("My Apps/Fractured (1) it's.AppImage"), LINK)


class SessionTests(unittest.TestCase):
    def launch(self, mode):
        calls = {}
        with tempfile.TemporaryDirectory() as state:
            online.Account(state).save('secret', 'Player')

            def run(args, env, game, compat, status, record):
                calls.update(args=args, env=env, record=record)
            with mock.patch.multiple(core, STATE_DIR=state, LOG=os.path.join(state, 'log'), steam_roots=lambda: [],
                    RESPONSES=str(ROOT / 'server/responses.json'),
                    find_game=lambda roots: ('/game', state), game_running=lambda: False, patch_game=lambda game: None,
                    find_proton=lambda roots, chosen=None: '/proton', configure_display=lambda compat: None, run_game=run,
                    write_launch_flag=lambda game, safe, offline: calls.update(offline=offline) or (lambda: None)), \
                    mock.patch.object(online, 'request_check',
                                      return_value=(200, '{"username": "Player", "token": "renewed"}')) as check:
                core.launch({'mode': mode})
                calls['contacted'] = check.called
                with open(os.path.join(state, 'log')) as stream:
                    calls['log'] = stream.read()
        return calls

    def test_online_session_uses_the_community_backend_only(self):
        calls = self.launch('online')
        self.assertIn('-flhost=https://lifeline.returnvector.net', calls['args'])
        self.assertIn('-discord=renewed', calls['args'])
        self.assertFalse(calls['offline'])
        self.assertFalse(calls['record'])
        self.assertNotIn('FSO_PLAYER_ID', calls['env'])
        self.assertNotIn('renewed', calls['log'])

    def test_offline_session_never_uses_the_account(self):
        calls = self.launch('solo')
        self.assertFalse(calls['contacted'])
        self.assertTrue(calls['offline'] and calls['record'])
        self.assertIn('-discord=offline', calls['args'])
        self.assertFalse([a for a in calls['args'] if 'renewed' in a or 'secret' in a or 'returnvector' in a])


if __name__ == '__main__':
    unittest.main()
