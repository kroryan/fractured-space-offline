"""Import only offline entitlement routes from reviewed official recordings.

Licenses, the bundle check and the owned-crew list are imported. Crew experience
is additive: entries for crew missing locally are added, existing values stay.
Account identity, statistics and all unrelated responses stay local.
The runtime still rewrites recorded identity per local player.
"""
import argparse
import hashlib
import json
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]


def path_of(entry):
    return urlsplit(entry['request']['url']).path


def key(entry):
    return entry['request']['method'], entry['request']['url']


def entitlement(entry):
    path = path_of(entry)
    return path.endswith('/licenses') or path in ('/licenses/bundle/check', '/offers/purchase_info')


def decoded(entry):
    """Upstream stores decoded JSON since 2.1; captures hold the raw body string."""
    content = entry['response']['content']
    return json.loads(content) if isinstance(content, str) else content


def encode(value):
    # Both local emulators serve the body string as recorded.
    return json.dumps(value, separators=(',', ':'))


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument('--source', required=True, type=Path)
    parser.add_argument('--release', required=True)
    parser.add_argument('--apply', action='store_true')
    args = parser.parse_args()
    upstream = json.loads(args.source.read_text(encoding='utf-8'))
    target = ROOT / 'server/responses.json'
    local = json.loads(target.read_text(encoding='utf-8'))
    selected = {key(e): e for e in upstream if entitlement(e)}
    if len(selected) != 4:
        raise ValueError('Unexpected entitlement route inventory; review before import.')
    missing = set(selected) - {key(e) for e in local}
    if missing:
        raise ValueError('Entitlement routes missing locally; review before import: %s' % missing)
    changed = []
    for entry in local:
        if key(entry) in selected:
            new = decoded(selected[key(entry)])
        elif path_of(entry).startswith('/o/crew_meta/'):
            new = dict(decoded(next(e for e in upstream if key(e) == key(entry))))
            new.update(decoded(entry))  # local progression wins
        else:
            continue
        if new != decoded(entry):
            entry['response']['content'] = encode(new)
            changed.append(path_of(entry))
    print('Reviewed entitlement routes:', len(selected), '; changed:', changed or 'none')
    if args.apply:
        target.write_bytes((json.dumps(local, indent=2) + '\n').encode('utf-8'))
        lock_path = ROOT / 'tools/bootstrapper-lock.json'
        lock = json.loads(lock_path.read_text(encoding='utf-8'))
        lock['entitlements'] = {'source': 'Official %s data/fireline-responses.json' % args.release,
            'source_sha256': hashlib.sha256(args.source.read_bytes()).hexdigest(),
            'routes': [path_of(e) for e in selected.values()],
            'policy': 'License, bundle and owned-crew routes imported; crew XP only added for crew missing locally; '
                      'profile, statistics and identity rewriting preserved.'}
        lock_path.write_bytes((json.dumps(lock, indent=2) + '\n').encode('utf-8'))


if __name__ == '__main__':
    main()
