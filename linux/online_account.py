"""Discord sign-in for the community servers (lifeline.returnvector.net).

Same flow as Tigerhacker/fractured-bootstrapper v2.1.2: the browser signs in with Discord and the
community backend hands the token back through a fracturedspace://auth/discord/<token> link.
The token is only ever sent to that backend and to the game on its command line.
"""
import http.client
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
from urllib.parse import unquote

HOST = 'lifeline.returnvector.net'
BACKEND = 'https://' + HOST
SIGN_IN_URL = ('https://discord.com/api/oauth2/authorize?client_id=518348437125857280'
               '&redirect_uri=https%3A%2F%2Flifeline.returnvector.net%2Fapi%2Fv0%2Fdiscord%2Foauth'
               '&response_type=code&scope=identify&state=launcher')
MANUAL_URL = BACKEND + '/static/discord_manual.html'
UPSTREAM_PATCH_LEVEL = '35'  # the client patch the backend knows this payload as
PENDING_SECONDS = 900
HANDLER = 'fractured-space-offline-sign-in.desktop'
# The token ends up on the game's command line: accept only characters that cannot break out of it.
TOKEN = re.compile(r'[A-Za-z0-9._~+/=-]{1,4096}')


class SignInError(Exception):
    """The backend refused the token; the player has to sign in again."""


class BackendError(Exception):
    """The community backend could not be reached or gave an unexpected answer."""


def valid_token(token):
    return bool(TOKEN.fullmatch(token or '')) and not token.startswith('-')


def token_from_link(link):
    match = re.fullmatch(r'fracturedspace://auth/discord/([^/]+)/?', link or '', re.I)
    token = unquote(match.group(1)) if match else ''
    return token if valid_token(token) else None


class Account:
    """The signed-in account, readable only by the current user."""

    def __init__(self, folder):
        self.path = os.path.join(folder, 'online-account.json')
        self.pending = os.path.join(folder, 'online-sign-in-pending')
        self.load()

    def load(self):
        try:
            with open(self.path, encoding='utf-8') as stream:
                data = json.load(stream)
            self.token, self.name = data.get('token') or '', data.get('name') or ''
        except (OSError, ValueError, AttributeError):
            self.token = self.name = ''

    def save(self, token, name=''):
        os.makedirs(os.path.dirname(self.path), exist_ok=True)
        temp = self.path + '.tmp'
        if os.path.exists(temp):
            os.unlink(temp)
        with os.fdopen(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600), 'w', encoding='utf-8') as stream:
            json.dump({'token': token, 'name': name}, stream)
        os.replace(temp, self.path)
        self.token, self.name = token, name

    def sign_out(self):
        for path in (self.path, self.pending):
            if os.path.exists(path):
                os.unlink(path)
        self.token = self.name = ''

    def begin(self):
        os.makedirs(os.path.dirname(self.pending), exist_ok=True)
        with open(self.pending, 'w'):
            pass

    def accept_link(self, link):
        """Store the token from a sign-in link, but only for a sign-in this launcher just started.

        Any web page can open such a link, so an unexpected one must not switch the account.
        """
        token = token_from_link(link)
        try:
            fresh = time.time() - os.path.getmtime(self.pending) < PENDING_SECONDS
        except OSError:
            fresh = False
        if not token or not fresh:
            return False
        os.unlink(self.pending)
        self.save(token)
        return True

    def check(self):
        """Ask the backend about the token. Stores the renewed token and returns an optional notice."""
        if not valid_token(self.token):
            raise SignInError('Sign in with Discord first.')
        status, body = request_check(self.token)
        if status == 401:
            self.sign_out()
            raise SignInError('The Discord sign-in has expired. Sign in again.')
        try:
            data = json.loads(body)
            name, token = data['username'], data['token']
        except (ValueError, KeyError, TypeError):
            raise BackendError('The community server gave an unexpected answer (HTTP %d).' % status)
        if status != 200 or not isinstance(name, str) or not isinstance(token, str) or not valid_token(token):
            raise BackendError('The community server gave an unexpected answer (HTTP %d).' % status)
        self.save(token, name)
        return data.get('message') or ''


def request_check(token):
    connection = http.client.HTTPSConnection(HOST, timeout=15)
    try:
        # The backend expects a GET with the token as its body.
        connection.request('GET', '/api/v0/discord/bearercheck', body=token.encode(), headers={
            'Content-Type': 'application/json', 'User-Agent': 'fractured-space-offline',
            'X-Patch-Level': UPSTREAM_PATCH_LEVEL})
        response = connection.getresponse()
        return response.status, response.read(1 << 20).decode('utf-8', 'replace')
    except (OSError, http.client.HTTPException) as error:
        raise BackendError('The community server could not be reached.\n%s' % error)
    finally:
        connection.close()


def program_command():
    """How the desktop should start this launcher, for every way it can be installed."""
    if os.environ.get('APPIMAGE'):
        return [os.environ['APPIMAGE']]
    script = os.path.abspath(sys.argv[0])
    wrapper = os.path.normpath(os.path.join(os.path.dirname(script), '..', '..', 'bin', 'fractured-space-offline'))
    return [wrapper] if os.access(wrapper, os.X_OK) else [sys.executable, script]


def handler_program(data_home):
    """A path for the handler's Exec line that needs no quoting.

    The generic xdg-open (COSMIC and other desktops besides GNOME and KDE) does not understand
    quotes in Exec: it skips the handler and gives the link back to the browser.
    """
    command = program_command()
    if len(command) == 1 and re.fullmatch(r'[A-Za-z0-9_./+-]+', command[0]):
        return command[0]
    script = os.path.join(data_home, 'fractured-space-offline', 'open-sign-in-link')
    os.makedirs(os.path.dirname(script), exist_ok=True)
    with open(script, 'w', encoding='utf-8') as stream:
        stream.write('#!/bin/sh\nexec %s "$@"\n' % ' '.join(shlex.quote(part) for part in command))
    os.chmod(script, 0o755)
    return script


def register_link_handler():
    """Make this launcher receive fracturedspace:// links (the online Bootstrapper does the same)."""
    data_home = os.environ.get('XDG_DATA_HOME') or os.path.expanduser('~/.local/share')
    folder = os.path.join(data_home, 'applications')
    program = handler_program(data_home)
    os.makedirs(folder, exist_ok=True)
    with open(os.path.join(folder, HANDLER), 'w', encoding='utf-8') as stream:
        stream.write('[Desktop Entry]\nType=Application\nName=Fractured Space Offline (sign-in link)\n'
                     'Exec=%s %%u\nIcon=fractured-space-offline\nTerminal=false\nNoDisplay=true\n'
                     'MimeType=x-scheme-handler/fracturedspace;\n' % program)
    for command in (['update-desktop-database', folder],
                    ['xdg-mime', 'default', HANDLER, 'x-scheme-handler/fracturedspace']):
        if shutil.which(command[0]):
            subprocess.run(command, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, timeout=15, check=False)
