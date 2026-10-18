#!/usr/bin/env python3
"""SOPS device enrollment; explicit rollout/sync manage reviewed deployment and invitations."""
import argparse
import base64
import copy
import configparser
from datetime import datetime
import fcntl
import hashlib
import ipaddress
import json
import os
from pathlib import Path
import re
import secrets
import shlex
import shutil
import subprocess
import sys
import tempfile
import uuid

import yaml
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

REPO = Path(__file__).resolve().parents[2]
STORES = {'netcup': 'xray_clients', 'cherry': 'xray_clients', 'amneziawg': 'amneziawg_clients'}
ALIASES = {'dmitry-travel-iphone': 'iphone', 'olga-travel-android': 'android'}
FAMILY = {
    'dmitry-travel-iphone': 'Дмитрий',
    'olga-travel-android': 'Ольга',
    'vera-ipad': 'Вера',
    'mother-android': 'Мама',
    'father-android': 'Папа',
}


class Refusal(Exception):
    """Only deliberately nonsecret messages may leave this module."""


def run(argv, data=None):
    result = subprocess.run(argv, input=data, capture_output=True, timeout=120)
    if result.returncode:
        raise Refusal(f'{Path(argv[0]).name} failed; sensitive tool output suppressed.')
    return result.stdout


def canonical(value):
    if not isinstance(value, str) or not re.fullmatch(r'[a-z0-9][a-z0-9_-]{0,63}', value):
        raise Refusal('Invalid device ID; use 1–64 lowercase letters, digits, _ or -.')
    return next((device for device, alias in ALIASES.items() if value == alias), value)


class ManifestLoader(yaml.SafeLoader):
    pass


def unique_mapping(loader, node):
    result = {}
    for key_node, value_node in node.value:
        key = loader.construct_object(key_node)
        if key in result:
            raise Refusal('Duplicate YAML mapping key in manifest.')
        result[key] = loader.construct_object(value_node)
    return result


ManifestLoader.add_constructor(yaml.resolver.BaseResolver.DEFAULT_MAPPING_TAG, unique_mapping)


def manifest(path):
    if not path:
        return {}
    try:
        doc = yaml.load(Path(path).read_text(), Loader=ManifestLoader)
        if not isinstance(doc, dict) or set(doc) != {'devices'} or not isinstance(doc['devices'], list):
            raise Refusal('Manifest must contain only a devices list.')
        result = {}
        for item in doc['devices']:
            if not isinstance(item, dict) or set(item) != {'id', 'name'}:
                raise Refusal('Each device needs exactly id and name; platform is not allowed.')
            device = canonical(item['id'])
            if device != item['id'] or device in result:
                raise Refusal('Duplicate or legacy manifest ID; use distinct canonical device IDs.')
            if not isinstance(item['name'], str) or not 1 <= len(item['name']) <= 80 or any(
                ord(c) < 32 or ord(c) == 127 for c in item['name']
            ):
                raise Refusal('Display name must be 1–80 characters without control characters.')
            result[device] = item
        return result
    except Refusal:
        raise
    except Exception:
        raise Refusal('Cannot parse manifest; details suppressed.') from None


def describe(device, records):
    device = canonical(device)
    name = records.get(device, {}).get('name', FAMILY.get(device, device))
    return {'id': device, 'name': name, 'label': 'Личный доступ'}


def decrypt(path):
    return json.loads(run(['sops', 'decrypt', '--output-type', 'json', str(path)]))


def files(directory):
    directory = Path(directory).expanduser()
    if not directory.is_absolute() or directory != directory.resolve():
        raise Refusal('Use an absolute canonical secrets directory without symlinks.')
    paths = {name: directory / f'{name}.sops.yml' for name in STORES}
    if any(p.is_symlink() or not p.is_file() for p in paths.values()):
        raise Refusal('Expected three regular SOPS files; symlinks/missing files are refused.')
    return paths


def invitation_file(paths):
    path = next(iter(paths.values())).parent / 'invitations.sops.yml'
    if path.is_symlink() or not path.is_file():
        raise Refusal('Invitation registry missing/unsafe. Preview invitations-migrate; never silently reissue.')
    return path


def fragment_key(value):
    try:
        if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_-]{43}', value):
            raise ValueError()
        key = base64.urlsafe_b64decode(value + '=')
        if len(key) != 32 or base64.urlsafe_b64encode(key).decode().rstrip('=') != value:
            raise ValueError()
        return key
    except Exception:
        raise Refusal('Invalid invitation key; value suppressed.') from None


def validate_invitations(registry):
    if set(registry) - {'format', 'inventory', 'pending', 'completed', 'devices', 'unassigned'} or not {'format', 'inventory', 'pending', 'completed', 'devices'} <= set(registry) or registry['format'] != 1:
        raise Refusal('Unsupported invitation registry; reconcile with SOPS before continuing.')
    inventory = registry['inventory']
    if inventory is not None:
        if not isinstance(inventory, dict) or any(canonical(d) != d or item.get('id') != d or
                set(item) != {'id', 'name'} or not isinstance(item['name'], str) for d, item in inventory.items()):
            raise Refusal('Invalid durable inventory baseline.')
    if registry['pending'] is not None and (set(registry['pending']) != {'id', 'devices'} or
            not re.fullmatch(r'[a-f0-9]{32,64}', registry['pending']['id'])):
        raise Refusal('Invalid durable pending marker.')
    ids, keys = set(), set()
    for item in registry.get('unassigned', []):
        if set(item) != {'id', 'key', 'status'} or item['status'] != 'unassigned' or not re.fullmatch(r'[A-Za-z0-9_-]{32}', item['id']) or item['id'] in ids:
            raise Refusal('Invalid unassigned invitation history; never assign or publish it automatically.')
        ids.add(item['id'])
        if item['key'] is not None:
            fragment_key(item['key'])
            if item['key'] in keys:
                raise Refusal('Duplicate invitation key; values suppressed.')
            keys.add(item['key'])
    for device, record in registry['devices'].items():
        if canonical(device) != device or set(record) != {'state', 'preferred', 'invitations'} or record['state'] not in ('active', 'revoking', 'revoked'):
            raise Refusal('Invalid invitation device state.')
        preferred = None
        for item in record['invitations']:
            if set(item) - {'id', 'key', 'status', 'publication', 'ciphertext_sha256'} or not {'id', 'key', 'status', 'publication'} <= set(item) or not re.fullmatch(r'[A-Za-z0-9_-]{32}', item['id']) or item['id'] in ids:
                raise Refusal('Invalid/duplicate invitation ID; values suppressed.')
            if 'ciphertext_sha256' in item and not re.fullmatch(r'[a-f0-9]{64}', item['ciphertext_sha256']):
                raise Refusal('Invalid durable ciphertext checksum.')
            ids.add(item['id'])
            if item['status'] not in ('active', 'revoked') or item['publication'] not in ('unknown', 'unpublished', 'published'):
                raise Refusal('Invalid invitation status.')
            if item['key'] is not None:
                fragment_key(item['key'])
                if item['key'] in keys:
                    raise Refusal('Invitation keys must be independent; values suppressed.')
                keys.add(item['key'])
            if record['state'] == 'revoked' and item['status'] != 'revoked':
                raise Refusal('Revoked device retains an active invitation.')
            if item['id'] == record['preferred']:
                preferred = item
        if record['preferred'] is not None and (record['state'] != 'active' or preferred is None or
                preferred['key'] is None or preferred['status'] != 'active'):
            raise Refusal('Invalid preferred invitation; no fallback/reissue is automatic.')
    return registry


def read_invitations(paths):
    return validate_invitations(decrypt(invitation_file(paths)))


def preferred_invitation(registry, device):
    record = registry['devices'].get(device)
    if not record or record['state'] != 'active' or not record['preferred']:
        raise Refusal(f'{device}: invitation UNKNOWN, revoked or ambiguous. Recover originals, or explicitly preview invitations-reissue DEVICE.')
    return next(i for i in record['invitations'] if i['id'] == record['preferred'])


def issue_invitation(registry, device):
    record = registry['devices'].setdefault(device, {'state': 'active', 'preferred': None, 'invitations': []})
    if record['state'] != 'active':
        raise Refusal('Reusing a revoked device ID is refused; use a new canonical device ID.')
    item = {'id': secrets.token_urlsafe(24), 'key': base64.urlsafe_b64encode(secrets.token_bytes(32)).decode().rstrip('='),
            'status': 'active', 'publication': 'unpublished'}
    record['invitations'].append(item); record['preferred'] = item['id']
    validate_invitations(registry)


def update_invitations(paths, registry, state, expected, expected_hashes=None):
    path = invitation_file(paths)
    original = path.read_bytes()
    documents = {s: decrypt(p) for s, p in paths.items()}
    all_paths = dict(paths, invitations=path)
    documents['invitations'] = validate_invitations(decrypt(path))
    if documents['invitations'] != expected:
        raise Refusal('Registry changed since preview; nothing overwritten.')
    originals = {s: p.read_bytes() for s, p in all_paths.items()}
    if originals['invitations'] != original:
        raise Refusal('Registry changed while reading; retry.')
    if expected_hashes is not None and {s: digest(b) for s, b in originals.items()} != expected_hashes:
        raise Refusal('SOPS changed since verification; completion refused.')
    update(all_paths, documents, dict(documents, invitations=registry), state, originals)


def encrypt(document, original, filename):
    # SOPS 3.13's set command cannot replace arrays. Stream the complete document
    # once instead, preserving all age recipients and the existing encryption policy.
    metadata = yaml.safe_load(original)['sops']
    supported = {'age', 'lastmodified', 'mac', 'version', 'unencrypted_suffix',
                 'kms', 'gcp_kms', 'azure_kv', 'hc_vault', 'pgp'}
    if set(metadata) - supported or any(metadata.get(k) for k in ('kms', 'gcp_kms', 'azure_kv', 'hc_vault', 'pgp')):
        raise Refusal('Unsupported SOPS key groups/encryption policy; use SOPS manually. Nothing installed.')
    if metadata.get('unencrypted_suffix', '_unencrypted') != '_unencrypted':
        raise Refusal('Custom SOPS plaintext policy is unsupported; nothing installed.')
    recipients = [v['recipient'] for v in metadata['age']]
    if not recipients or any(not re.fullmatch(r'age1[0-9a-z]+', r) for r in recipients):
        raise Refusal('Expected existing age recipients; nothing installed.')
    encrypted = run(['sops', 'encrypt', '--age', ','.join(recipients), '--input-type', 'json',
                     '--output-type', 'yaml', '--filename-override', str(filename),
                     '--unencrypted-suffix', metadata.get('unencrypted_suffix', '_unencrypted')],
                    json.dumps(document).encode())
    # Fail before any staging write if ambient SOPS creation rules left data clear.
    def sealed(clear, cipher):
        if clear is None:
            return cipher is None  # SOPS leaves YAML null structural values clear.
        if isinstance(clear, dict):
            return isinstance(cipher, dict) and all(k in cipher and sealed(v, cipher[k]) for k, v in clear.items())
        if isinstance(clear, list):
            return isinstance(cipher, list) and len(clear) == len(cipher) and all(sealed(a, b) for a, b in zip(clear, cipher))
        return isinstance(cipher, str) and cipher.startswith('ENC[AES256_GCM,')
    if not sealed(document, yaml.safe_load(encrypted)):
        raise Refusal('SOPS left a data value unencrypted; nothing installed or staged in plaintext.')
    return encrypted


def key_bytes(value):
    try:
        decoded = base64.b64decode(value, validate=True)
        if len(decoded) != 32:
            raise ValueError()
        return decoded
    except Exception:
        raise Refusal('Invalid AWG key encoding; value suppressed.') from None


def public(private):
    return base64.b64encode(X25519PrivateKey.from_private_bytes(key_bytes(private)).public_key().public_bytes_raw()).decode()


def validate(documents):
    """Checks directly tied to these existing credential schemas, without logging values."""
    index, uuids, keys, addresses = {}, set(), set(), set()
    awg = documents['amneziawg']
    if public(awg['amneziawg_server_private_key']) != awg['amneziawg_server_public_key']:
        raise Refusal('AWG server keypair mismatch; values suppressed.')
    for field in ('amneziawg_server_private_key', 'amneziawg_server_public_key', 'amneziawg_header_protection_key'):
        keys.add(key_bytes(awg[field]))
    if len(keys) != 3:
        raise Refusal('Conflicting shared AWG keys; values suppressed.')
    netcup = documents['netcup']
    if not re.fullmatch(r'[A-Za-z0-9_-]{43}', netcup['xray_reality_private_key']) or not re.fullmatch(
        r'[0-9a-f]{16}', netcup['xray_reality_short_id']
    ):
        raise Refusal('Invalid shared REALITY settings; values suppressed.')
    for store, field in STORES.items():
        index[store] = {}
        if not isinstance(documents[store][field], list):
            raise Refusal('Expected a client list in each SOPS file.')
        for peer in documents[store][field]:
            label = peer['name' if store == 'amneziawg' else 'email']
            device = canonical(label)
            if device in index[store] or label != ALIASES.get(device, device):
                raise Refusal(f'Conflicting/duplicate device label on {store}.')
            index[store][device] = peer
            if store != 'amneziawg':
                value = str(uuid.UUID(peer['id']))
                if value in uuids:
                    raise Refusal('Duplicate UUID across Xray servers/devices; values suppressed.')
                uuids.add(value)
            else:
                addr = ipaddress.IPv4Address(peer['address'])
                if addr not in ipaddress.IPv4Network('10.203.60.0/24') or not 2 <= int(str(addr).split('.')[-1]) <= 254 or addr in addresses:
                    raise Refusal('Conflicting/out-of-pool AWG address; value suppressed.')
                addresses.add(addr)
                if public(peer['private_key']) != peer['public_key']:
                    raise Refusal('AWG client keypair mismatch; values suppressed.')
                for field in ('private_key', 'public_key', 'preshared_key'):
                    value = key_bytes(peer[field])
                    if value in keys:
                        raise Refusal('Duplicate AWG key/PSK; values suppressed.')
                    keys.add(value)
    return index


def show(index, devices, records):
    print('DEVICE\tNAME\tNETCUP\tCHERRY\tOVH\tAWG IPv4\tCOMPLETE')
    for device in sorted(devices):
        info = describe(device, records)
        present = [device in index[s] for s in STORES]
        address = index['amneziawg'].get(device, {}).get('address', '-')
        print('\t'.join([device, info['name'],
                         *('yes' if p else '-' for p in present), address,
                         'yes' if all(present) else 'no']))


def plan(documents, index, devices, revoke=False, complete=False):
    proposed = copy.deepcopy(documents)
    for device in devices:
        present = [device in index[s] for s in STORES]
        if any(present) and not all(present) and not (revoke or complete):
            raise Refusal(f'{device}: partial enrollment. Review list, then explicitly use --complete-missing; existing credentials will be preserved.')
    addresses = {p['address'] for p in index['amneziawg'].values()}
    free = iter(f'10.203.60.{n}' for n in range(2, 255) if f'10.203.60.{n}' not in addresses)
    for device in devices:
        for store, field in STORES.items():
            if revoke:
                proposed[store][field] = [p for p in proposed[store][field]
                    if canonical(p['name' if store == 'amneziawg' else 'email']) != device]
            elif device not in index[store]:
                label = ALIASES.get(device, device)
                if store != 'amneziawg':
                    peer = {'email': label, 'id': str(uuid.uuid4())}
                else:
                    address = next(free, None)
                    if address is None:
                        raise Refusal('AWG IPv4 pool exhausted; nothing written.')
                    private = X25519PrivateKey.generate()
                    b64 = lambda value: base64.b64encode(value).decode()
                    peer = {'name': label, 'address': address,
                            'private_key': b64(private.private_bytes_raw()),
                            'public_key': b64(private.public_key().public_bytes_raw()),
                            'preshared_key': b64(secrets.token_bytes(32))}
                proposed[store][field].append(peer)
    validate(proposed)
    return proposed


def digest(data):
    return hashlib.sha256(data).hexdigest()


def durable(path, data):
    with path.open('xb') as stream:
        os.chmod(path, 0o600)
        stream.write(data); stream.flush(); os.fsync(stream.fileno())


def sync_directory(path):
    fd = os.open(path, os.O_RDONLY)
    try:
        os.fsync(fd)
    finally:
        os.close(fd)


def read_journal(pending, paths):
    journal = json.loads((pending / 'transaction.json').read_text())
    if journal['directory'] != str(next(iter(paths.values())).parent):
        raise Refusal('Pending transaction belongs to another secrets directory.')
    for name in journal['changed']:
        if name not in paths:
            raise Refusal('Invalid transaction journal.')
        for folder, hashes in [('old', journal['old']), ('new', journal['new'])]:
            if digest((pending / folder / paths[name].name).read_bytes()) != hashes[name]:
                raise Refusal('Transaction backup integrity failure; no files overwritten.')
    for name in paths:
        if digest(paths[name].read_bytes()) not in (journal['old'][name], journal['new'][name]):
            raise Refusal('SOPS file changed outside the pending transaction; manual reconciliation required.')
    return journal


def rollback(pending, paths):
    journal = read_journal(pending, paths)
    for name in journal['changed']:
        orphan = paths[name].parent / f'.{name}.enroll-new'
        if orphan.exists() or orphan.is_symlink():
            orphan.unlink()
        # Replace from a copy: retain the original backup if rollback itself is interrupted.
        target = paths[name]
        temporary = target.parent / f'.{name}.enroll-restore'
        if temporary.exists():
            temporary.unlink()
        durable(temporary, (pending / 'old' / target.name).read_bytes())
        os.replace(temporary, target)
    sync_directory(next(iter(paths.values())).parent)
    shutil.rmtree(pending)


def update(paths, documents, proposed, state, originals):
    changed = [s for s in paths if documents[s] != proposed[s]]
    if not changed:
        return
    pending = state / 'pending'
    if any(paths[s].read_bytes() != originals[s] for s in paths):
        raise Refusal('SOPS files changed since preview; nothing installed.')
    pending.mkdir(mode=0o700)
    try:
        (pending / 'old').mkdir(mode=0o700); (pending / 'new').mkdir(mode=0o700)
        for name in changed:
            durable(pending / 'old' / paths[name].name, originals[name])
            stage = pending / 'new' / paths[name].name
            durable(stage, encrypt(proposed[name], originals[name], paths[name]))
            os.chmod(stage, 0o600)
            if decrypt(stage) != proposed[name]:
                raise Refusal('Encrypted roundtrip differs from plan; nothing installed.')
        # Revalidate all three documents together before any source replacement.
        validate({s: proposed[s] for s in STORES})
        if 'invitations' in proposed:
            validate_invitations(proposed['invitations'])
        journal = {'directory': str(next(iter(paths.values())).parent), 'changed': changed,
                   'old': {s: digest(originals[s]) for s in paths},
                   'new': {s: digest((pending / 'new' / paths[s].name).read_bytes()) if s in changed
                           else digest(originals[s]) for s in paths}}
        durable(pending / 'prepared.json', json.dumps(journal).encode())
        os.replace(pending / 'prepared.json', pending / 'transaction.json')
        for folder in (pending / 'old', pending / 'new', pending, state):
            sync_directory(folder)
        # Detect external SOPS-editor changes while preparing the batch.
        if any(paths[s].read_bytes() != originals[s] for s in paths):
            raise Refusal('SOPS files changed during planning; nothing installed.')
        for name in changed:
            target = paths[name]
            temporary = target.parent / f'.{name}.enroll-new'
            durable(temporary, (pending / 'new' / target.name).read_bytes())
            os.replace(temporary, target)
            sync_directory(target.parent)
        sync_directory(next(iter(paths.values())).parent)
    except BaseException:
        if (pending / 'transaction.json').exists():
            rollback(pending, paths)
        else:
            shutil.rmtree(pending)
        raise
    # Keep encrypted originals for deliberate rollback after a successful update.
    backup = state / f'backup-{uuid.uuid4().hex}'
    pending.rename(backup)
    sync_directory(state)
    shutil.rmtree(backup / 'new')
    return backup


def confirm():
    if input('Apply this entire batch to LOCAL SOPS only? Type apply: ').strip() != 'apply':
        raise Refusal('Cancelled; nothing changed.')


def protected_directory(value):
    path = Path(value).expanduser()
    deliveries = REPO / '.private/deliveries'
    in_repo = path == REPO or REPO in path.parents
    if not path.is_absolute() or path != path.resolve() or (in_repo and path != deliveries and deliveries not in path.parents) or any(
        p in ('Mobile Documents', 'CloudStorage', 'iCloud Drive') for p in path.parts
    ):
        raise Refusal('Use a canonical nonsynced directory outside Git or within .private/deliveries only.')
    for parent in (path, *path.parents):
        if not parent.exists():
            continue
        mode = parent.stat().st_mode
        private = parent == REPO / '.private' or parent == deliveries or deliveries in parent.parents
        if not parent.is_dir() or (private and (mode & 0o7777 != 0o700 or parent.stat().st_uid != os.getuid())) or (
            mode & 0o022 and not (mode & 0o1000 and parent.stat().st_uid == 0)
        ):
            raise Refusal('Unsafe output parent: require real directories, private delivery ancestors 0700, and no writable shared parents.')
    if path.exists() and (not path.is_dir() or path.stat().st_mode & 0o077):
        raise Refusal('Existing output directory must be private (chmod 700).')
    return path


def save_receipt(path, value):
    temporary = path.with_suffix('.new')
    # Reserved temporary name; an interrupted replacement can be safely retried.
    temporary.unlink(missing_ok=True)
    durable(temporary, json.dumps(value, ensure_ascii=False, sort_keys=True).encode())
    os.replace(temporary, path)
    sync_directory(path.parent)


def rollout_command(arguments, *, allow_failure=False):
    # No subprocess logs, debug callbacks, interactive child prompts or secret errors.
    environment = dict(os.environ, ANSIBLE_LOG_PATH=os.devnull, ANSIBLE_DEBUG='false',
                       ANSIBLE_DISPLAY_ARGS_TO_STDOUT='false', ANSIBLE_DIFF_ALWAYS='false',
                       ANSIBLE_STDOUT_CALLBACK='default', ANSIBLE_VERBOSITY='0', PYTHONDONTWRITEBYTECODE='1')
    result = subprocess.run(arguments, stdin=subprocess.DEVNULL, capture_output=True,
                            cwd=REPO, env=environment, timeout=3600)
    if result.returncode and not allow_failure:
        raise Refusal('Rollout step failed; sensitive tool output suppressed.')
    return result.returncode == 0


def package_receipt(package, device, batch_id):
    receipt = json.loads((package / 'package.json').read_text())
    if receipt.get('format') != 2:
        raise Refusal('Legacy single-PDF package preserved. Explicit migration to a new delivery directory is required.')
    if receipt['device'] != device or receipt['batch_id'] != batch_id or not re.fullmatch(
        r'[A-Za-z0-9_-]{32}', receipt['invitation_id']
    ):
        raise Refusal('Package receipt differs from batch; nothing overwritten.')
    expected = set(receipt['files']) | {'package.json'}
    actual = set()
    for p in package.rglob('*'):
        if p.is_symlink() or p.stat().st_mode & 0o077:
            raise Refusal('Unsafe package permissions or symlink; nothing published.')
        if p.is_file():
            relative = str(p.relative_to(package)); actual.add(relative)
            if relative != 'package.json' and digest(p.read_bytes()) != receipt['files'].get(relative):
                raise Refusal('Package integrity failure; nothing overwritten or published.')
    if actual != expected:
        raise Refusal('Incomplete package; preserve it and reconcile before retrying.')
    public = package / 'public'
    if {str(p.relative_to(public)) for p in public.rglob('*') if p.is_file()} != {
        'index.html', 'portal.css', 'portal.js', f'invitations/{receipt["invitation_id"]}.bin'
    }:
        raise Refusal('Unexpected public package files.')
    for name in ('index.html', 'portal.css', 'portal.js'):
        if (public / name).read_bytes() != (REPO / 'apps/clients' / name).read_bytes():
            raise Refusal('Package common assets differ; nothing published.')
    if not (public / 'invitations' / f'{receipt["invitation_id"]}.bin').read_bytes().startswith(b'KPA1'):
        raise Refusal('Invalid ciphertext envelope.')
    return receipt


def known_invitations(root, device):
    found = []
    if root.exists():
        for path in sorted(root.glob('*/rollout.json')):
            journal = json.loads(path.read_text())
            invitation = journal.get('packages', {}).get(device)
            if invitation:
                if not isinstance(invitation, str) or not re.fullmatch(r'[A-Za-z0-9_-]{32}', invitation):
                    raise Refusal('Invalid retained invitation ID; value suppressed.')
                found.append((invitation, 'published' if journal.get('published') else 'publication unconfirmed', path))
    return found


def scan_invitations(roots, records):
    """Read retained private evidence only. Return secrets in memory, never logs."""
    from urllib.parse import urlsplit, parse_qs
    evidence, blobs, urls = {}, {}, []
    unreadable_pdfs = 0
    for root in dict.fromkeys(roots):
        root = protected_directory(str(root))
        if not root.exists():
            continue
        items = [p for p in root.rglob('*') if p.name != '.DS_Store']
        if any(p.is_symlink() or p.stat().st_mode & 0o077 for p in items):
            raise Refusal('Unsafe retained private material; fix permissions/symlinks before migration.')
        owners = {}
        for p in items:
            if p.name == 'rollout.json':
                journal = json.loads(p.read_text())
                if not journal.get('published'):
                    raise Refusal('Incomplete retained rollout: reconcile with its original code/inputs before migration.')
                for device, invitation in journal.get('packages', {}).items():
                    device = canonical(device)
                    owners[p.parent / device] = device
                    entry = evidence.setdefault(invitation, {'device': device, 'key': None, 'publication': 'published'})
                    if entry['device'] != device:
                        raise Refusal('Conflicting invitation/device receipts.')
                    entry['publication'] = 'published'
            elif p.name == 'package.json':
                receipt = json.loads(p.read_text()); device = canonical(receipt['device'])
                owners[p.parent] = device
                invitation = receipt['invitation_id']
                entry = evidence.setdefault(invitation, {'device': device, 'key': None, 'publication': 'unknown'})
                if entry['device'] != device:
                    raise Refusal('Conflicting invitation/device receipts; reconcile before migration.')
                for relative, expected in receipt.get('files', {}).items():
                    candidate = p.parent / relative
                    if not candidate.is_relative_to(p.parent) or '..' in Path(relative).parts or Path(relative).is_absolute():
                        raise Refusal('Unsafe retained receipt filename.')
                    if candidate.is_file() and digest(candidate.read_bytes()) != expected:
                        raise Refusal('Retained package hash differs; preserve evidence and reconcile.')
            elif p.is_file() and re.fullmatch(r'[A-Za-z0-9_-]{32}\.bin', p.name):
                blobs.setdefault(p.stem, []).append(p)
        def owner(p):
            for parent in p.parents:
                if parent in owners:
                    return owners[parent]
                if parent.name in records:
                    return parent.name
            return None
        for p in items:
            if p.name == 'invitation.txt':
                urls.append((p.read_text().strip(), owner(p)))
            elif p.suffix == '.pdf':
                # Existing packaging environment already provides pikepdf. No new dependency.
                reader = '''import json,sys,pikepdf
try:
 with pikepdf.open(sys.argv[1],password='dima') as pdf:
  print(json.dumps([str(a.get('/A',{}).get('/URI','')) for page in pdf.pages for a in page.get('/Annots',[]) if '#i=' in str(a.get('/A',{}).get('/URI',''))]))
except Exception: print('null')
'''
                found = json.loads(run([str(REPO / '.venv/bin/python'), '-c', reader, str(p)]))
                if found is None:
                    unreadable_pdfs += 1
                else:
                    urls.extend((url, owner(p)) for url in found)
    ignored = 0
    dummy_ids = set()
    for url, device in urls:
        parsed = urlsplit(url); params = parse_qs(parsed.fragment)
        if parsed.scheme != 'https' or parsed.netloc != 'connect.kudyablik.eu' or set(params) != {'i', 'k'}:
            raise Refusal('Unexpected retained invitation URL; details suppressed.')
        invitation, key = params['i'][0], params['k'][0]
        fragment_key(key)
        if not re.fullmatch(r'[A-Za-z0-9_-]{32}', invitation) or url != f'https://connect.kudyablik.eu/#i={invitation}&k={key}':
            raise Refusal('Noncanonical invitation URL; manual recovery required to preserve it exactly.')
        demo = False
        for blob in blobs.get(invitation, []):
            b = blob.read_bytes()
            if b[:4] != b'KPA1':
                raise Refusal('Invalid retained invitation envelope.')
            try:
                model = json.loads(AESGCM(fragment_key(key)).decrypt(b[4:16], b[16:], b'KPA1:' + invitation.encode()))
            except Exception:
                raise Refusal(f'UNKNOWN: retained invitation ID {invitation} failed authenticated decryption; no migration/reissue.') from None
            actual = canonical(model['device']); demo = demo or bool(model.get('demo'))
            if device is not None and actual != device:
                raise Refusal('Decrypted invitation does not match retained device evidence.')
            device = actual
        if demo:
            evidence.pop(invitation, None)
            dummy_ids.add(invitation)
        if demo:
            ignored += 1
            continue
        entry = evidence.setdefault(invitation, {'device': device, 'key': None, 'publication': 'unknown'})
        if entry['device'] is None:
            entry['device'] = device
        if device is None:
            device = entry['device']
        if entry['device'] != device or entry['key'] not in (None, key):
            raise Refusal('Conflicting retained invitation keys/devices; nothing migrated.')
        entry['key'] = key
    for invitation in set(blobs) - set(evidence) - dummy_ids:
        evidence[invitation] = {'device': None, 'key': None, 'publication': 'unknown'}
    for invitation in evidence:
        if not re.fullmatch(r'[A-Za-z0-9_-]{32}', invitation):
            raise Refusal('Invalid invitation ID in retained receipts.')
    return evidence, unreadable_pdfs, ignored


def migrate_invitations(args, records, paths, state):
    if (state / 'pending').exists() or (state / 'sync-pending.json').exists():
        raise Refusal('Pending operation blocks migration; retain its original root/code and reconcile first.')
    registry = read_invitations(paths)
    if registry['pending']:
        raise Refusal('Durable pending operation blocks migration; reconcile first.')
    evidence, unreadable, ignored = scan_invitations(
        [REPO / '.private/deliveries', Path.home() / 'kudyablik-access', Path(args.output_root)], records)
    proposed = copy.deepcopy(registry)
    unassigned = proposed.setdefault('unassigned', [])
    for invitation, found in evidence.items():
        device = found['device']
        if device is None:
            current = next((i for i in unassigned if i['id'] == invitation), None)
            if current:
                if found['key'] is not None and current['key'] not in (None, found['key']):
                    raise Refusal('Unassigned history conflicts with retained evidence.')
                current['key'] = current['key'] or found['key']
            else:
                unassigned.append({'id': invitation, 'key': found['key'], 'status': 'unassigned'})
            print(f'UNKNOWN owner for retained invitation ID {invitation}; preserved in encrypted unassigned history, never eligible for generation/assignment/publication.')
            continue
        if any(i['id'] == invitation for i in unassigned):
            raise Refusal('Invitation is quarantined as unassigned; no automatic reassignment.')
        record = proposed['devices'].setdefault(device, {'state': 'active', 'preferred': None, 'invitations': []})
        current = next((i for i in record['invitations'] if i['id'] == invitation), None)
        if current:
            if found['key'] is not None and current['key'] not in (None, found['key']):
                raise Refusal('Registry and retained invitation disagree; nothing migrated.')
            current['key'] = current['key'] or found['key']
            if found['publication'] == 'published':
                current['publication'] = 'published'
        else:
            record['invitations'].append({'id': invitation, 'key': found['key'], 'status': 'active', 'publication': found['publication']})
    index = validate({s: decrypt(p) for s, p in paths.items()})
    existing = set().union(*(set(v) for v in index.values()))
    for device, record in proposed['devices'].items():
        if device not in records and device not in existing:
            record['state'] = 'revoked'; record['preferred'] = None
            for item in record['invitations']:
                item['status'] = 'revoked'
        eligible = [i for i in record['invitations'] if i['key'] is not None and i['status'] == 'active']
        if record['preferred'] is None and record['state'] == 'active' and len(eligible) == 1:
            record['preferred'] = eligible[0]['id']
    for selection in getattr(args, 'prefer', []) or []:
        device, invitation = selection.split('=', 1)
        proposed['devices'][canonical(device)]['preferred'] = invitation
    validate_invitations(proposed)
    for device in sorted(set(records) | set(proposed['devices'])):
        record = proposed['devices'].get(device, {'invitations': [], 'preferred': None})
        count = sum(i['key'] is not None for i in record['invitations'])
        print(f'{device}: {count} recovered keys / {len(record["invitations"])} known IDs; preferred ' + ('available' if record['preferred'] else 'UNKNOWN/ambiguous'))
        for item in record['invitations']:
            if item['key'] is None:
                print(f'{device}: UNKNOWN key for invitation ID {item["id"]}')
    print(f'Read-only migration preview; {unreadable} unreadable PDFs, {ignored} authenticated dummy URL occurrences ignored. Original files are preserved.')
    if args.apply:
        if set(records) != existing or any(set(v) != existing for v in index.values()):
            raise Refusal('Migration requires the complete authorized inventory and complete SOPS enrollment; reconcile first.')
        baseline = state / 'sync.json'
        if baseline.exists() and json.loads(baseline.read_text())['devices'] != records:
            raise Refusal('Legacy baseline differs from inventory; reconcile before migration.')
        if proposed['inventory'] not in (None, records):
            raise Refusal('Durable baseline differs; use sync, not migration.')
        confirm()
        proposed['inventory'] = records
        update_invitations(paths, proposed, state, registry)
        print('Recovered invitations encrypted in LOCAL SOPS. Commit/back up ciphertext separately; no publication or reissue.')


def generate_all(args, records, paths, state):
    root = protected_directory(args.output_root)
    deliveries = REPO / '.private/deliveries'
    if root != deliveries and deliveries not in root.parents:
        raise Refusal('generate-all writes only to the ignored .private/deliveries subtree.')
    if not records:
        raise Refusal('Empty authorized inventory.')
    source = Path(args.manifest or REPO / 'devices.yml').resolve()
    inputs = [source] + ([] if args.demo else [*paths.values(), invitation_file(paths)])
    fingerprints = {p: digest(p.read_bytes()) for p in inputs}
    if not args.demo:
        if (state / 'pending').exists() or (state / 'sync-pending.json').exists():
            raise Refusal('Pending operation blocks regeneration; reconcile/resume first.')
        registry = read_invitations(paths)
        index = validate({s: decrypt(p) for s, p in paths.items()})
        if registry['pending'] or registry['inventory'] != records or any(set(v) != set(records) for v in index.values()):
            raise Refusal('Inventory/SOPS are not a completed authorized baseline; migration/sync/reconciliation required.')
        for device in records:
            preferred_invitation(registry, device)
    root.mkdir(parents=True, exist_ok=True, mode=0o700)
    batch = root / f'{datetime.now():%Y-%m-%d}-guides-{uuid.uuid4().hex[:12]}'
    batch.mkdir(mode=0o700)
    try:
        for device in records:
            if any(digest(p.read_bytes()) != h for p, h in fingerprints.items()):
                raise Refusal('Inventory/SOPS changed during regeneration; discard incomplete output and retry.')
            # The existing generator reads the same SOPS ID/key; demo never reads SOPS.
            run([str(REPO / '.venv/bin/python'), str(REPO / 'apps/clients/generate.py'), device, str(batch / device),
                 '--demo' if args.demo else '--existing', '--manifest', str(source),
                 '--secrets-dir', str(next(iter(paths.values())).parent) if paths else args.secrets_dir, '--delivery-only'])
            package = batch / device
            for relative in ('invitation/invitation.txt', 'offline/guide-ios.pdf', 'offline/guide-android.pdf'):
                (package / 'delivery' / relative).rename(package / Path(relative).name)
            shutil.rmtree(package / 'delivery')
            (package / 'package.json').unlink()  # Completed receipts are disposable.
        if any(digest(p.read_bytes()) != h for p, h in fingerprints.items()):
            raise Refusal('Inventory/SOPS changed during regeneration; retry.')
    except BaseException:
        shutil.rmtree(batch)
        raise
    for device in records:
        print(f'{device}: {batch / device}')
    print('Private guides only; no server connections, publication or new real invitation IDs/keys. Retained originals untouched.')


def public_file(relative):
    from urllib.error import HTTPError
    from urllib.request import Request, urlopen
    if relative not in ('index.html', 'portal.css', 'portal.js') and not re.fullmatch(r'invitations/[A-Za-z0-9_-]{32}\.bin', relative):
        raise Refusal('Invalid public artifact path.')
    url = f'https://connect.kudyablik.eu/{relative}'
    try:
        with urlopen(Request(url, headers={'Cache-Control': 'no-cache'}), timeout=20) as response:
            data = response.read(1024 * 1024 + 1)
            if response.geturl() != url or len(data) > 1024 * 1024:
                raise ValueError()
            return data
    except HTTPError as error:
        code = error.code; error.close()
        if code == 404:
            return None
    except Exception:
        pass
    raise Refusal('Public ciphertext retrieval failed; sensitive diagnostics suppressed.')


def public_ciphertext(invitation):
    if not re.fullmatch(r'[A-Za-z0-9_-]{32}', invitation):
        raise Refusal('Invalid public invitation ID.')
    return public_file(f'invitations/{invitation}.bin')


def verify_publication(invitation, expected):
    if public_ciphertext(invitation) != expected:
        raise Refusal('Public ciphertext is missing/different; publication is NOT confirmed. Retry the reviewed batch.')


def authenticate_bundle(data, item, device, index):
    try:
        if data[:4] != b'KPA1' or not 33 <= len(data) <= 1024 * 1024:
            raise ValueError()
        model = json.loads(AESGCM(fragment_key(item['key'])).decrypt(
            data[4:16], data[16:], b'KPA1:' + item['id'].encode()))
        if canonical(model['device']) != device or model.get('demo'):
            raise ValueError()
        for n, store in enumerate(('netcup', 'cherry')):
            value = json.loads(model['connections'][n]['files'][0]['content'])['outbounds'][0]['settings']['vnext'][0]['users'][0]['id']
            if value != index[store][device]['id']:
                raise ValueError()
        profile = configparser.ConfigParser(interpolation=None)
        profile.read_string(model['connections'][2]['files'][0]['content'])
        peer = index['amneziawg'][device]
        if profile['Interface']['PrivateKey'] != peer['private_key'] or profile['Peer']['PresharedKey'] != peer['preshared_key'] or not any(
            a.strip().split('/')[0] == peer['address'] for a in profile['Interface']['Address'].split(',')
        ):
            raise ValueError()
    except Exception:
        raise Refusal('Ciphertext authentication/device/credential check failed; nothing published.') from None


def publish_pending(args, records, paths, state):
    """Reviewed static-only copy; durable expected hashes resolve lost-output retries."""
    if (state / 'pending').exists() or (state / 'sync-pending.json').exists():
        raise Refusal('Resume/reconcile the pending operation before publishing.')
    registry = read_invitations(paths)
    index = validate({s: decrypt(p) for s, p in paths.items()})
    if registry['pending'] or registry['inventory'] != records or any(set(v) != set(records) for v in index.values()):
        raise Refusal('Publication requires the completed authorized inventory and complete credentials.')
    inputs = [*paths.values(), REPO / 'devices.yml'] + [
        p for folder in ('apps/clients', 'apps/amneziawg', 'playbooks', 'inventory') for p in (REPO / folder).rglob('*')
        if p.is_file() and p.suffix in ('.py', '.sh', '.typ', '.html', '.css', '.js', '.yml', '.j2')]
    fingerprints = {str(p): digest(p.read_bytes()) for p in inputs}
    def unchanged():
        if manifest(args.manifest or REPO / 'devices.yml') != records or any(
            not Path(p).is_file() or digest(Path(p).read_bytes()) != h for p, h in fingerprints.items()
        ) or read_invitations(paths) != registry:
            raise Refusal('Publication inputs changed; preview again. No automatic replacement.')
    root = protected_directory(args.output_root)
    if root != REPO / '.private/deliveries' and REPO / '.private/deliveries' not in root.parents:
        raise Refusal('Publication drafts must stay under ignored .private/deliveries.')
    supplied = getattr(args, 'publication_dir', None)
    if args.apply and not supplied:
        raise Refusal('Preview publish-pending first, then approve its exact --publication-dir.')
    if supplied:
        batch = protected_directory(supplied)
        if root not in batch.parents or not batch.is_dir():
            raise Refusal('Use the exact existing reviewed publication directory.')
        receipt = json.loads((batch / 'publication.json').read_text())
        if receipt.get('format') != 1 or receipt['inputs'] != fingerprints:
            raise Refusal('Publication source inputs changed; preserve the draft and preview again.')
    else:
        selected = {d: preferred_invitation(registry, d)['id'] for d in records
                    if preferred_invitation(registry, d)['publication'] == 'unpublished'}
        if not selected:
            print('No pending preferred invitations; no writes/publication.'); return
        root.mkdir(parents=True, exist_ok=True, mode=0o700)
        batch = root / f'{datetime.now():%Y-%m-%d}-publication-{uuid.uuid4().hex[:12]}'
        batch.mkdir(mode=0o700); (batch / 'public/invitations').mkdir(parents=True, mode=0o700)
        receipt = {'format': 1, 'inputs': fingerprints, 'devices': selected, 'ciphertexts': {}, 'assets': {}}
        for name in ('index.html', 'portal.css', 'portal.js'):
            data = (REPO / 'apps/clients' / name).read_bytes()
            durable(batch / 'public' / name, data); receipt['assets'][name] = digest(data)
        for device, invitation in selected.items():
            item = preferred_invitation(registry, device)
            data = public_ciphertext(invitation)
            if data is not None:
                if digest(data) != item.get('ciphertext_sha256'):
                    raise Refusal('Unrecognized existing ciphertext; never overwrite it. Reconcile before publishing.')
            else:
                with tempfile.TemporaryDirectory(dir=batch) as temporary:
                    package = Path(temporary) / 'package'
                    run([str(REPO / '.venv/bin/python'), str(REPO / 'apps/clients/generate.py'), device, str(package),
                         '--existing', '--manifest', str(Path(args.manifest or REPO / 'devices.yml').resolve()),
                         '--secrets-dir', str(next(iter(paths.values())).parent)])
                    package_receipt(package, device, None)
                    data = (package / 'public/invitations' / (invitation + '.bin')).read_bytes()
            authenticate_bundle(data, item, device, index)
            durable(batch / 'public/invitations' / (invitation + '.bin'), data)
            receipt['ciphertexts'][invitation] = digest(data)
        unchanged(); save_receipt(batch / 'publication.json', receipt)
    selected = receipt['devices']; expected_files = {'publication.json', 'public', 'public/invitations',
        'public/index.html', 'public/portal.css', 'public/portal.js'} | {
        f'public/invitations/{i}.bin' for i in selected.values()}
    if not selected or set(receipt['ciphertexts']) != set(selected.values()) or {
        str(p.relative_to(batch)) for p in batch.rglob('*')} != expected_files or any(
        p.is_symlink() or p.stat().st_mode & 0o077 for p in batch.rglob('*')
    ):
        raise Refusal('Publication draft contains unsafe/unexpected files.')
    for name in ('index.html', 'portal.css', 'portal.js'):
        data = (batch / 'public' / name).read_bytes()
        if data != (REPO / 'apps/clients' / name).read_bytes() or digest(data) != receipt['assets'][name]:
            raise Refusal('Reviewed common assets changed; nothing published.')
        print(f'{name}: {len(data)} bytes; SHA256 {digest(data)}')
    for device, invitation in selected.items():
        item = preferred_invitation(registry, device) if device in records else None
        data = (batch / 'public/invitations' / (invitation + '.bin')).read_bytes()
        if not item or item['id'] != invitation or digest(data) != receipt['ciphertexts'][invitation]:
            raise Refusal('Publication differs from the reviewed preferred invitations.')
        authenticate_bundle(data, item, device, index)
        print(f'{device}: {invitation}.bin; {len(data)} bytes; SHA256 {digest(data)}; {item["publication"]}')
    approval = ['./apps/clients/enroll.sh', 'publish-pending', '--publication-dir', str(batch), '--apply']
    if args.manifest:
        approval += ['--manifest', str(Path(args.manifest).resolve())]
    print('Static assets + ciphertext ONLY: no configuration changes, deletions, VPN deployment or restarts.\nApprove: ' + shlex.join(approval))
    if not args.apply:
        return batch
    if next(iter(paths.values())).parent != REPO / 'secrets':
        raise Refusal('Production publication refuses alternative SOPS files. Tests must mock execution.')
    if input('Publish only these reviewed static assets/ciphertexts? Type publish: ').strip() != 'publish':
        raise Refusal('Publication cancelled.')
    unchanged(); before = copy.deepcopy(registry); missing = False
    for device, invitation in selected.items():
        item = preferred_invitation(registry, device)
        data = (batch / 'public/invitations' / (invitation + '.bin')).read_bytes()
        live = public_ciphertext(invitation)
        if live is not None and (live != data or digest(live) != item.get('ciphertext_sha256')):
            raise Refusal('Different/unrecognized live ciphertext; nothing overwritten.')
        if live is None and item['publication'] == 'published':
            raise Refusal('Previously published invitation missing; review a separate repair.')
        missing = missing or live is None
        item['ciphertext_sha256'] = digest(data)
    update_invitations(paths, registry, state, before)
    unchanged()
    if missing or any(preferred_invitation(registry, d)['publication'] == 'unpublished' for d in selected):
        rollout_command(['ansible-playbook', '-i', str(REPO / 'inventory/hosts.yml'), str(REPO / 'playbooks/clients-site.yml'),
                         '--limit', 'apps-ovh', '-e', 'clients_site_preparation_approved=true',
                         '-e', 'clients_site_publication_only=true', '-e', json.dumps({'clients_public_dir': str(batch / 'public')})])
    for invitation in selected.values():
        verify_publication(invitation, (batch / 'public/invitations' / (invitation + '.bin')).read_bytes())
    for name in receipt['assets']:
        if public_file(name) != (batch / 'public' / name).read_bytes():
            raise Refusal('Public frontend differs; publication is NOT confirmed. Retry the reviewed batch.')
    unchanged(); before = copy.deepcopy(registry)
    for device in selected:
        preferred_invitation(registry, device)['publication'] = 'published'
    update_invitations(paths, registry, state, before)
    print(f'Published: {len(selected)} invitations VERIFIED byte-for-byte over public HTTPS; durable SOPS status saved.')
    return batch


def sync_plan(records, baseline, index, *, pending=None):
    existing = set().union(*(set(v) for v in index.values()))
    if baseline is None:
        if set(records) != existing or any(set(v) != existing for v in index.values()):
            raise Refusal('Initial sync must contain ALL existing complete SOPS identities, with no additions/removals. Bootstrap the full inventory first.')
        return [], [], []
    added = sorted(set(records) - set(baseline))
    removed = sorted(set(baseline) - set(records))
    renamed = sorted(d for d in set(records) & set(baseline) if records[d] != baseline[d])
    if len(removed) >= 3 or (removed and len(removed) * 2 >= len(baseline)):
        raise Refusal('Unexpected mass removal blocked (three devices or half the inventory). Reconcile inventory; no override is provided.')
    if not pending and (not set(baseline) <= existing or existing - (set(baseline) | set(records))):
        raise Refusal('SOPS identities drifted from the last sync; reconcile explicitly before continuing.')
    for d in existing:
        if not all(d in v for v in index.values()):
            raise Refusal('Partial enrollment blocks sync. Inspect list/recover and explicitly complete it first.')
    return added, removed, renamed


def remove_invitation(invitation):
    from urllib.error import HTTPError
    from urllib.request import urlopen
    rollout_command(['ansible-playbook', '-i', str(REPO / 'inventory/hosts.yml'),
                     str(REPO / 'playbooks/clients-invitation-remove.yml'), '--limit', 'apps-ovh',
                     '-e', 'clients_invitation_removal_approved=true', '-e', f'clients_invitation_id={invitation}'])
    try:
        with urlopen(f'https://connect.kudyablik.eu/invitations/{invitation}.bin', timeout=20):
            pass
    except HTTPError as exc:
        code = exc.code
        exc.close()
        if code == 404:
            return
    except Exception:
        pass
    raise Refusal('Invitation removal could not be verified as HTTPS 404; resume sync later.')


def sync_devices(args, records, paths, state):
    root = protected_directory(args.output_root)
    registry = read_invitations(paths)
    paths = dict(paths, invitations=invitation_file(paths))
    registry_bytes = paths['invitations'].read_bytes()
    if validate_invitations(decrypt(paths['invitations'])) != registry:
        raise Refusal('Registry changed while reading; retry.')
    baseline_file, pending_file = state / 'sync.json', state / 'sync-pending.json'
    baseline_doc = json.loads(baseline_file.read_text()) if baseline_file.exists() else None
    baseline = registry['inventory']
    pending = json.loads(pending_file.read_text()) if pending_file.exists() else None
    if pending and registry['completed'] == pending['id'] and registry['pending'] is None and baseline == records and pending['devices'] == records:
        # The durable commit completed before the disposable local receipt did.
        if args.apply:
            with (state / 'lock').open('a') as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                if read_invitations(paths) != registry or json.loads(pending_file.read_text()) != pending:
                    raise Refusal('Completion state changed while waiting; retry.')
                save_receipt(baseline_file, {'format': 2, 'devices': records})
                pending_file.unlink(); sync_directory(state)
        print('Durable sync already complete; only local receipt cleanup remains. No server contact.')
        return
    if registry['pending'] and (not pending or registry['pending']['id'] != pending['id']):
        raise Refusal('Durable pending operation has no matching local journal. Fail closed: follow DISASTER_RECOVERY reconciliation; do not bootstrap or reissue.')
    if baseline_doc and baseline_doc['devices'] != baseline and not pending:
        raise Refusal('Local/durable baselines differ. Preview invitations-migrate or reconcile; do not infer removals.')
    if (state / 'pending').exists():
        raise Refusal('Interrupted SOPS transaction: run recover, then recover --apply before sync.')
    originals = {s: p.read_bytes() for s, p in paths.items()}
    if originals['invitations'] != registry_bytes:
        raise Refusal('Registry changed while planning; retry.')
    hashes = {s: digest(b) for s, b in originals.items()}
    documents = {s: decrypt(p) for s, p in paths.items()}
    if any(p.read_bytes() != originals[s] for s, p in paths.items()):
        raise Refusal('SOPS changed while reading; retry.')
    index = validate(documents)
    if pending and (pending['devices'] != records or pending['previous'] not in (baseline, records)
                    or pending['output_root'] != str(root)
                    or pending.get('migrate_delivery', False) != getattr(args, 'migrate_delivery', False)):
        raise Refusal('Pending sync differs from inventory/baseline/output root. Restore the reviewed inputs; no automatic migration.')
    previous = pending['previous'] if pending else baseline
    reference = previous if previous is not None else set().union(*(set(v) for v in index.values()))
    print('SYNC: LOCAL read-only plan until explicitly confirmed.')
    print('Add: ' + (', '.join(sorted(set(records) - set(reference))) or 'none'))
    print(('Remove VPN credentials on ALL THREE servers: ' if previous is not None else
           'Bootstrap omissions (NOT removal authorization): ') +
          (', '.join(sorted(set(reference) - set(records))) or 'none'))
    print('Rename display metadata / refresh delivery: ' + (', '.join(sorted(
        d for d in set(records) & set(previous or {}) if records[d] != previous[d])) or 'none'))
    added, removed, renamed = sync_plan(records, previous, index, pending=pending)
    receipts = pending['invitations'] if pending else {}
    missing_receipts = []
    for device in removed:
        if device not in receipts:
            receipts[device] = sorted(i['id'] for i in registry['devices'].get(device, {}).get('invitations', []))
        if not receipts[device]:
            missing_receipts.append(device)
    if missing_receipts:
        raise Refusal('No durable invitation history for: ' + ', '.join(missing_receipts) +
                      '. Sync removal blocked; reconcile IDs explicitly or use separately reviewed manual revocation.')
    if root.exists():
        for path in root.glob('*/rollout.json'):
            journal = json.loads(path.read_text())
            if not journal.get('published') and (not pending or journal['batch_id'] != pending['id']):
                raise Refusal(f'Incomplete rollout blocks sync: {path.parent}. Reconcile it before changing desired state.')
            if journal.get('format') != 2 and set(journal.get('devices', {})) & set(added + renamed):
                print(f'Legacy delivery preserved: {path.parent}; refresh reuses the recovered preferred invitation and VPN credentials.')
                if not getattr(args, 'migrate_delivery', False):
                    raise Refusal('Recover invitations into SOPS, review the refresh, then explicitly add --migrate-delivery. Originals are preserved.')
    if baseline is None:
        print('BOOTSTRAP ONLY: record all existing identities locally; no credential changes, deployment or publication.')
    else:
        print('Apply: one local SOPS transaction -> verify/deploy once per server -> dual-PDF deliveries for additions/renames -> publish -> remove known withdrawn ciphertext.')
        print('TRUSTED FAMILY: additions inherit existing Plex, JetKVM and RDP access; no guest isolation.')
    for device, invitations in receipts.items():
        print(f'{device}: remove known ciphertext IDs: ' + ', '.join(invitations))
    if removed:
        print('UNKNOWN older/manual invitations may exist; opaque server ciphertext cannot prove enumeration. Imported credentials will be revoked separately.')
    proposed = plan(documents, index, added)
    proposed = plan(proposed, validate(proposed), removed, revoke=True)
    for device in renamed:
        preferred_invitation(registry, device)
    for device in added:
        if device in registry['devices']:
            preferred_invitation(registry, device)  # Never resurrect revoked IDs.
    if not args.apply:
        return
    if not (added or removed or renamed or pending) and baseline is not None:
        print('Desired inventory already synchronized; no writes or server contact.'); return
    if next(iter(paths.values())).parent != REPO / 'secrets':
        raise Refusal('Production sync refuses alternative SOPS files. Tests must mock execution.')
    if input('Apply this reviewed sync (trusted-family access)? Type apply: ').strip() != 'apply':
        raise Refusal('Cancelled; nothing changed.')
    if removed and input('DESTRUCTIVE: revoke on all VPN servers and remove known invitations. Type REMOVE ' + ' '.join(removed) + ': ').strip() != 'REMOVE ' + ' '.join(removed):
        raise Refusal('Removal confirmation did not match; nothing changed.')
    state.mkdir(parents=True, exist_ok=True, mode=0o700); os.chmod(state, 0o700)
    try:
        with (state / 'lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            if manifest(args.target) != records or any(p.read_bytes() != originals[s] for s, p in paths.items()):
                raise Refusal('Inventory/SOPS changed since preview; nothing updated.')
            if (json.loads(baseline_file.read_text()) if baseline_file.exists() else None) != baseline_doc or (
                json.loads(pending_file.read_text()) if pending_file.exists() else None) != pending:
                raise Refusal('Sync receipt changed while waiting for confirmation; rerun.')
            if (state / 'pending').exists():
                raise Refusal('Enrollment transaction needs recovery first.')
            if baseline is None:
                registry['inventory'] = records
                update(paths, documents, dict(documents, invitations=registry), state, originals)
                save_receipt(baseline_file, {'format': 2, 'devices': records})
                print('Durable SOPS baseline established. No deployment or credential changes.'); return
            if pending is None:
                pending = {'format': 2, 'id': uuid.uuid4().hex, 'devices': records, 'previous': baseline,
                           'output_root': str(root), 'before': hashes, 'after': None,
                           'migrate_delivery': getattr(args, 'migrate_delivery', False),
                           'invitations': receipts, 'removed_invitations': []}
                save_receipt(pending_file, pending)
            if pending['after'] is None and hashes != pending['before']:
                # update() may have committed before sync recorded its return. Its
                # encrypted transaction backup proves exactly which files changed.
                committed = [json.loads(p.read_text()) for p in state.glob('backup-*/transaction.json')]
                if not any(j['old'] == pending['before'] and j['new'] == hashes and
                           j['directory'] == str(next(iter(paths.values())).parent) for j in committed):
                    raise Refusal('Unexplained SOPS change during pending sync; preserve receipts and reconcile.')
                pending['after'] = hashes
            if pending['after'] is not None and hashes != pending['after']:
                raise Refusal('SOPS changed after enrollment; refuse credential rotation on retry.')
            if pending['after'] is None:
                durable_registry = copy.deepcopy(registry)
                durable_registry['pending'] = {'id': pending['id'], 'devices': records}
                for device in added:
                    if device not in durable_registry['devices']:
                        issue_invitation(durable_registry, device)
                for device in removed:
                    durable_registry['devices'][device]['state'] = 'revoking'
                    durable_registry['devices'][device]['preferred'] = None
                proposed['invitations'] = durable_registry
                if proposed != documents:
                    update(paths, documents, proposed, state, originals)
                pending['after'] = {s: digest(p.read_bytes()) for s, p in paths.items()}
            save_receipt(pending_file, pending)
        # rollout takes the same lock itself; internal confirmation is already held
        # by the reviewed sync intent, and all standalone mutations are now blocked.
        delivery = {d: records[d] for d in added + renamed}
        rollout(args, delivery, paths, state, confirmed=True, deployment_only=not delivery, batch_token=pending['id'])
        if manifest(args.target) != records or any(digest(p.read_bytes()) != pending['after'][s] for s, p in paths.items()):
            raise Refusal('Inventory/SOPS changed during sync; stopped before invitation deletion.')
        for invitation in sorted({i for values in receipts.values() for i in values}):
            if invitation not in pending['removed_invitations']:
                remove_invitation(invitation)
                pending['removed_invitations'].append(invitation); save_receipt(pending_file, pending)
        with (state / 'lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            registry = read_invitations(paths)
            original_registry = copy.deepcopy(registry)
            registry['inventory'] = records; registry['pending'] = None; registry['completed'] = pending['id']
            for device in removed:
                record = registry['devices'][device]
                record['state'] = 'revoked'; record['preferred'] = None
                for item in record['invitations']:
                    item['status'] = 'revoked'
            for device in delivery:
                item = preferred_invitation(registry, device)
                if item['publication'] == 'unpublished':
                    item['publication'] = 'published'
            update_invitations(paths, registry, state, original_registry, pending['after'])
            save_receipt(baseline_file, {'format': 2, 'devices': records})
            pending_file.unlink(); sync_directory(state)
        print(f'Synchronized: {len(added)} added, {len(renamed)} renamed, {len(removed)} removals VERIFIED on Netcup/Cherry/OVH; {len(pending["removed_invitations"])} known ciphertext removals verified. Older invitations may remain unknown.')
        print('Back up/commit devices.yml and all encrypted SOPS changes before cleaning completed deliveries. No Git action is automatic.')
    except BaseException:
        retry = shlex.join(['./apps/clients/enroll.sh', 'sync', '--manifest', str(Path(args.target).resolve()),
                            '--state-dir', str(state), '--output-root', str(root), '--apply'] +
                           (['--migrate-delivery'] if getattr(args, 'migrate_delivery', False) else []))
        print(f'Sync incomplete; revocation is NOT declared complete. No cross-server rollback. Preserve {pending_file}.\nSafe retry: {retry}', file=sys.stderr)
        raise Refusal('Sync failed; revocation is NOT declared complete. Sensitive diagnostics suppressed.') from None


def rollout(args, records, paths, state, *, confirmed=False, deployment_only=False, batch_token=None):
    if not records and not deployment_only:
        raise Refusal('Rollout requires a nonempty device manifest.')
    root = protected_directory(args.output_root)
    if (state / 'pending').exists():
        raise Refusal('Recover the interrupted local enrollment before rollout.')
    paths = dict(paths, invitations=invitation_file(paths))
    registry = read_invitations(paths)
    selected = {d: preferred_invitation(registry, d) for d in records}
    originals = {s: p.read_bytes() for s, p in paths.items()}
    documents = {s: decrypt(p) for s, p in paths.items()}
    if any(p.read_bytes() != originals[s] for s, p in paths.items()):
        raise Refusal('SOPS changed while reading; retry after the editor closes.')
    if documents['invitations'] != registry:
        raise Refusal('Registry changed while planning; retry.')
    if confirmed and (state / 'sync-pending.json').exists() and json.loads(
        (state / 'sync-pending.json').read_text())['after'] != {s: digest(b) for s, b in originals.items()}:
        raise Refusal('SOPS differs from the approved pending sync; stopped before deployment.')
    index = validate(documents)
    for device in records:
        if not all(device in index[s] for s in STORES):
            raise Refusal(f'{device}: incomplete enrollment. Run add-batch preview first.')
    # Freeze the existing deployment inputs, not another credential registry.
    inputs = list(paths.values()) + [p for directory in ('playbooks', 'inventory', 'apps/clients', 'apps/amneziawg')
                                    for p in (REPO / directory).rglob('*')
                                    if p.is_file() and (p.name.endswith('Caddyfile') or p.suffix in
                                        ('.yml', '.j2', '.service', '.py', '.sh', '.html', '.css', '.js', '.typ'))]
    fingerprints = {str(p): digest(p.read_bytes()) for p in inputs}
    if any(fingerprints[str(p)] != digest(originals[s]) for s, p in paths.items()):
        raise Refusal('SOPS changed during planning; retry.')
    batch_id = batch_token or digest(json.dumps(records, sort_keys=True, ensure_ascii=False).encode())
    if registry['pending'] and (registry['pending']['id'] != batch_id or registry['pending']['devices'] != (manifest(args.target) if confirmed else records)):
        raise Refusal('Durable pending operation differs; resume/reconcile its original journal.')
    matches = []
    if root.exists():
        for path in root.glob('*/rollout.json'):
            saved = json.loads(path.read_text())
            if not saved.get('published') and saved['batch_id'] != batch_id:
                raise Refusal(f'Another incomplete rollout is retained at {path.parent}; reconcile it before starting a new batch.')
            if saved.get('format') != 2 and set(saved.get('devices', {})) & set(records):
                if not getattr(args, 'migrate_delivery', False):
                    raise Refusal(f'Legacy rollout preserved at {path.parent}. Review an explicit --migrate-delivery replacement; old PDFs, invitation IDs and VPN credentials are retained.')
                print(f'EXPLICIT delivery refresh: {path.parent} retained; same preferred invitation, dual PDFs and VPN credentials.')
            if saved['batch_id'] == batch_id:
                matches.append((path.parent, saved))
    if len(matches) > 1:
        raise Refusal('Multiple receipts for this manifest; reconcile them before rollout.')
    batch, journal = matches[0] if matches else (
        root / f'{datetime.now():%Y-%m-%d}-{batch_id[:12]}',
        {'format': 2, 'batch_id': batch_id, 'inputs': fingerprints, 'devices': records,
         'servers': {}, 'packages': {}, 'published': False})
    if registry['pending'] and not confirmed and not matches:
        raise Refusal('Interrupted rollout journal lost; fail closed and follow explicit disaster-recovery reconciliation.')
    finished_checkpoint = not confirmed and journal['published'] and registry['pending'] is None and registry['completed'] == batch_id
    only_registry_changed = set(journal['inputs']) == set(fingerprints) and all(
        old == fingerprints[p] for p, old in journal['inputs'].items() if p != str(paths['invitations']))
    if journal['inputs'] != fingerprints and not (finished_checkpoint and only_registry_changed):
        raise Refusal(f'Inputs changed since this batch began. Preserve/reconcile {batch}; do not reuse old packages. Use a separate --output-root for an intentionally new rollout.')
    if batch.exists():
        protected_directory(str(batch))
        if not (batch / 'rollout.json').is_file():
            raise Refusal(f'Unjournaled output exists: {batch}; preserve it before retrying.')
    print(f'Batch: {batch}\nDevices: {len(records)}; published: {journal["published"]}')
    show(index, records, records)
    for store in STORES:
        print(f'{store}: verify live configuration/readiness; deploy once only if needed (last receipt: {journal["servers"].get(store, "not verified")}).')
    print('Order: all three servers verified -> reuse/generate private packages -> ONE additive publication; no invitation deletions.')
    print('Side effects: VPN-project restarts if needed (Cherry includes its VPN Caddy); AWG restart skips shared firewall reload. No routing/Tailscale changes.')
    print('TRUSTED FAMILY: selected devices inherit existing Plex, JetKVM and RDP access; no guest isolation.')
    print(f'Delivery: {batch}/DEVICE/{{invitation.txt,guide-ios.pdf,guide-android.pdf}}; internal public/private staging stays separate.')
    retry = shlex.join(['./apps/clients/enroll.sh', 'rollout', str(Path(args.target).resolve()),
                        '--output-root', str(root), '--state-dir', str(state), '--apply'] +
                       (['--migrate-delivery'] if getattr(args, 'migrate_delivery', False) else []))
    if not args.apply:
        print('Read-only LOCAL plan: no server contact, output writes or publication.')
        print('Apply/resume: ' + retry)
        return
    if next(iter(paths.values())).parent != REPO / 'secrets':
        raise Refusal('Production rollout refuses an alternative secrets directory. Tests must mock execution.')
    if not confirmed and input('Deploy, generate and publish this TRUSTED FAMILY batch? Type apply: ').strip() != 'apply':
        raise Refusal('Cancelled; nothing changed.')
    state.mkdir(parents=True, exist_ok=True, mode=0o700)
    os.chmod(state, 0o700)
    with (state / 'lock').open('a') as lock:
        fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        if (state / 'pending').exists():
            raise Refusal('Enrollment recovery is pending; nothing deployed.')
        if (state / 'sync-pending.json').exists() and not confirmed:
            raise Refusal('A sync is pending; resume sync instead of a separate rollout.')
        root.mkdir(parents=True, exist_ok=True, mode=0o700)
        batch.mkdir(mode=0o700, exist_ok=True)
        receipt_path = batch / 'rollout.json'
        # Re-read after acquiring the shared enrollment/rollout lock.
        if receipt_path.exists():
            if json.loads(receipt_path.read_text()) != journal:
                raise Refusal('Rollout changed while waiting for confirmation; rerun preview.')
        if finished_checkpoint and only_registry_changed:
            journal['inputs'] = fingerprints
        if not confirmed and registry['pending'] is None and not journal['published']:
            original_registry = copy.deepcopy(registry)
            registry['pending'] = {'id': batch_id, 'devices': records}
            update_invitations(paths, registry, state, original_registry)
            fingerprints[str(paths['invitations'])] = digest(paths['invitations'].read_bytes())
            journal['inputs'] = fingerprints
        save_receipt(receipt_path, journal)
        staging = batch / '.staging'; staging.mkdir(mode=0o700, exist_ok=True)
        packages = staging / 'private-packages'; packages.mkdir(mode=0o700, exist_ok=True)
        metadata = staging / 'devices.yml'
        metadata.write_text(yaml.safe_dump({'devices': list(records.values())}, allow_unicode=True))
        base = ['ansible-playbook', '-i', str(REPO / 'inventory/hosts.yml')]
        def ansible(playbook, host, *extra, allow_failure=False):
            return rollout_command(base + [str(REPO / f'playbooks/{playbook}.yml'), '--limit', host, *extra], allow_failure=allow_failure)
        def unchanged():
            if (state / 'pending').exists() or any(not Path(p).is_file() or digest(Path(p).read_bytes()) != h for p, h in fingerprints.items()):
                raise Refusal('Inputs changed during rollout; stopped before the next step.')
        step = 'preflight'
        try:
            unchanged()
            rollout_command([str(REPO / '.venv/bin/python'), '-c', 'import cryptography, pikepdf, typst'])
            for playbook in ('netcup', 'cherry', 'amneziawg', 'clients-rollout', 'clients-site'):
                rollout_command(base + [str(REPO / f'playbooks/{playbook}.yml'), '--syntax-check'])
            for store, host in [('netcup', 'vpn-netcup'), ('cherry', 'vpn-cherry'), ('amneziawg', 'apps-ovh')]:
                step = store
                unchanged()
                if not ansible('clients-rollout', host, '--tags', 'verify', allow_failure=True):
                    journal['servers'][store] = 'pending'; save_receipt(receipt_path, journal)
                    print(f'{store}: deploying credentials once.')
                    ansible(store, host, '--tags', 'peers')
                    if not ansible('clients-rollout', host, '--tags', 'verify', allow_failure=True):
                        ansible('clients-rollout', host, '--tags', 'activate', '-e', 'clients_rollout_activation_approved=true')
                    ansible('clients-rollout', host, '--tags', 'verify')
                journal['servers'][store] = 'verified'; save_receipt(receipt_path, journal)
                print(f'{store}: verified.')
            for device in records:
                step = f'package {device}'; unchanged()
                package = packages / device
                if not package.exists():
                    preparing = packages / f'.{device}-new'
                    if preparing.exists() and not (preparing / 'package.json').exists():
                        shutil.rmtree(preparing)  # Unfinished, never delivered/published.
                    if not preparing.exists():
                        rollout_command([str(REPO / '.venv/bin/python'), str(REPO / 'apps/clients/generate.py'),
                                         device, str(preparing), '--existing', '--manifest', str(metadata), '--batch-id', batch_id])
                    package_receipt(preparing, device, batch_id)
                    preparing.rename(package); sync_directory(packages)
                record = package_receipt(package, device, batch_id)
                if record['invitation_id'] != selected[device]['id']:
                    raise Refusal('Package invitation differs from durable preferred ID; no publication.')
                destination = batch / device
                source_files = {'invitation.txt': package / 'delivery/invitation/invitation.txt',
                                **{f'guide-{v}.pdf': package / f'delivery/offline/guide-{v}.pdf' for v in ('ios', 'android')}}
                if not destination.exists():
                    temporary = staging / f'delivery-{device}'
                    if temporary.exists():
                        shutil.rmtree(temporary)
                    temporary.mkdir(mode=0o700)
                    for name, source in source_files.items():
                        durable(temporary / name, source.read_bytes())
                    sync_directory(temporary); temporary.rename(destination); sync_directory(batch)
                if destination.is_symlink() or {p.name for p in destination.iterdir()} != set(source_files) or any(
                    (destination / n).is_symlink() or (destination / n).stat().st_mode & 0o077 or
                    (destination / n).read_bytes() != p.read_bytes() for n, p in source_files.items()
                ):
                    raise Refusal('Existing delivery files differ; nothing overwritten.')
                journal['packages'][device] = record['invitation_id']; save_receipt(receipt_path, journal)
            if not journal['published']:
                step = 'publication'; unchanged()
                public = staging / 'public'
                if public.exists():
                    shutil.rmtree(public)  # Only reconstruct this batch's local public staging.
                public.mkdir(mode=0o700); (public / 'invitations').mkdir(mode=0o700)
                for name in ('index.html', 'portal.css', 'portal.js'):
                    durable(public / name, (REPO / 'apps/clients' / name).read_bytes())
                for device in records:
                    record = package_receipt(packages / device, device, batch_id)
                    name = record['invitation_id'] + '.bin'
                    if selected[device]['publication'] == 'unpublished':
                        durable(public / 'invitations' / name, (packages / device / 'public/invitations' / name).read_bytes())
                if any((public / 'invitations').iterdir()):
                    ansible('clients-site', 'apps-ovh', '-e', 'clients_site_preparation_approved=true',
                            '-e', json.dumps({'clients_public_dir': str(public)}))
                    for path in (public / 'invitations').glob('*.bin'):
                        verify_publication(path.stem, path.read_bytes())
                journal['published'] = True; save_receipt(receipt_path, journal)
            if not confirmed and registry['pending'] is not None:
                original_registry = copy.deepcopy(registry)
                registry['pending'] = None; registry['completed'] = batch_id
                for device in records:
                    item = preferred_invitation(registry, device)
                    if item['publication'] == 'unpublished':
                        item['publication'] = 'published'
                update_invitations(paths, registry, state, original_registry,
                                   {s: fingerprints[str(p)] for s, p in paths.items()})
                journal['inputs'][str(paths['invitations'])] = digest(paths['invitations'].read_bytes())
                save_receipt(receipt_path, journal)
            print(f'Complete: {len(records)} devices; 3 servers verified; {len(journal["packages"])} invitation deliveries ready. Existing published ciphertext preserved.')
            for device in records:
                print(f'{device}: {batch / device}')
            print('Send each invitation deliberately via E2EE; keep the weak-password PDF as a separate offline fallback. Do not send .staging/.')
            return batch
        except BaseException:
            print(f'Stopped at {step}. Last verified server receipts: {journal["servers"]}. Publication confirmed: {journal["published"]}.', file=sys.stderr)
            print(f'Partial server changes are NOT rolled back. Retained batch: {batch}', file=sys.stderr)
            print('Resume the enclosing sync; separate rollout retries are blocked.' if confirmed else
                  'Safe retry: ' + retry, file=sys.stderr)
            raise Refusal('Rollout incomplete; sensitive diagnostics suppressed.') from None


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['list', 'validate', 'add', 'add-batch', 'revoke', 'recover', 'describe', 'rollout', 'sync',
                                          'invitations-migrate', 'invitations-reissue', 'generate-all', 'publish-pending'])
    parser.add_argument('target', nargs='?')
    parser.add_argument('--manifest')
    parser.add_argument('--secrets-dir', default=str(REPO / 'secrets'))
    parser.add_argument('--state-dir', default=str(Path.home() / 'Library/Application Support/bedrin-infra/enrollment'))
    parser.add_argument('--output-root', default=str(REPO / '.private/deliveries'), help='Protected rollout/delivery parent (default: <repo>/.private/deliveries)')
    parser.add_argument('--trusted-family', action='store_true', help='Acknowledge existing home access; not an enforced security group')
    parser.add_argument('--complete-missing', action='store_true')
    parser.add_argument('--migrate-delivery', action='store_true', help='Explicit legacy guide refresh using recovered preferred SOPS invitations; preserve originals')
    parser.add_argument('--apply', action='store_true', help='Confirm this command; rollout/sync can deploy, publish and revoke')
    parser.add_argument('--demo', action='store_true', help='generate-all only: dummy profiles; never decrypt SOPS')
    parser.add_argument('--prefer', action='append', help='Migration only: DEVICE=existing-ID, when several recovered invitations exist')
    parser.add_argument('--publication-dir', help='Exact reviewed publish-pending draft; --apply requires this path')
    args = parser.parse_args()
    os.umask(0o077)
    try:
        if args.command == 'sync':
            args.target = args.target or args.manifest or str(REPO / 'devices.yml')
        records = manifest(args.target if args.command in ('add-batch', 'rollout', 'sync') else (args.manifest or str(REPO / 'devices.yml')))
        if args.command == 'describe':
            print(json.dumps(describe(args.target, records), ensure_ascii=False)); return 0
        if args.demo and args.command != 'generate-all':
            raise Refusal('--demo is only supported by generate-all.')
        paths = {} if args.demo else files(args.secrets_dir)
        state = Path(args.state_dir).expanduser()
        if not state.is_absolute() or state != state.resolve() or state == REPO or REPO in state.parents or any(
            p in ('Mobile Documents', 'CloudStorage', 'iCloud Drive') for p in state.parts
        ):
            raise Refusal('State/backups require a canonical, nonsynced directory outside Git.')
        if args.command == 'rollout':
            rollout(args, records, paths, state)
            return 0
        if args.command == 'sync':
            sync_devices(args, records, paths, state)
            return 0
        if args.command in ('generate-all', 'publish-pending'):
            # No rollout/Ansible remote entry point is called here.
            state.mkdir(parents=True, exist_ok=True, mode=0o700)
            with (state / 'lock').open('a') as lock:
                fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
                if args.command == 'generate-all':
                    generate_all(args, records, paths, state)
                else:
                    publish_pending(args, records, paths, state)
            return 0
        state.mkdir(parents=True, exist_ok=True, mode=0o700)
        os.chmod(state, 0o700)
        with (state / 'lock').open('a') as lock:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
            pending = state / 'pending'
            if args.command == 'recover':
                if not pending.exists():
                    print('No interrupted enrollment.'); return 0
                prepared = (pending / 'transaction.json').exists()
                if prepared:
                    if 'invitations' in json.loads((pending / 'transaction.json').read_text())['old']:
                        paths = dict(paths, invitations=invitation_file(paths))
                    journal = read_journal(pending, paths)
                    print('Encrypted originals to restore: ' + ', '.join(journal['changed']))
                print('Rollback interrupted LOCAL transaction; no server changes. Unprepared staging never installs source files.')
                if args.apply:
                    confirm()
                    if prepared:
                        rollback(pending, paths)
                    else:
                        shutil.rmtree(pending)
                return 0
            if pending.exists():
                raise Refusal('Interrupted enrollment detected. Run recover, then recover --apply before continuing.')
            if (state / 'sync-pending.json').exists() and args.command not in ('list', 'validate'):
                raise Refusal('Sync is pending; resume sync before a separate credential mutation.')
            if args.command == 'invitations-migrate':
                migrate_invitations(args, records, paths, state)
                return 0
            if args.command == 'invitations-reissue':
                registry = read_invitations(paths); device = canonical(args.target)
                index = validate({s: decrypt(p) for s, p in paths.items()})
                if registry['pending'] or registry['inventory'] != records or device not in records or any(device not in v for v in index.values()):
                    raise Refusal('Reissue requires a completed authorized inventory and complete credentials; reconcile first.')
                print(f'{device}: EXPLICIT new invitation ID/key; previous IDs retained. No deployment/publication. Old missing keys remain unrecoverable.')
                if args.apply:
                    if input(f'Type REISSUE {device}: ').strip() != f'REISSUE {device}':
                        raise Refusal('Reissue cancelled.')
                    original_registry = copy.deepcopy(registry)
                    issue_invitation(registry, device)
                    update_invitations(paths, registry, state, original_registry)
                    print('New invitation persisted in LOCAL SOPS. Back up/commit ciphertext before separate approved publication.')
                return 0
            if args.command not in ('list', 'validate') and read_invitations(paths)['pending']:
                raise Refusal('Durable operation is pending; resume/reconcile before any separate credential mutation.')
            originals = {s: p.read_bytes() for s, p in paths.items()}
            documents = {s: decrypt(p) for s, p in paths.items()}
            if any(p.read_bytes() != originals[s] for s, p in paths.items()):
                raise Refusal('SOPS files changed while reading; retry after the editor closes.')
            index = validate(documents)
            existing = set().union(*(set(v) for v in index.values()))
            if args.command in ('list', 'validate'):
                show(index, existing | set(records), records)
                print('Credential schema/uniqueness/keypair checks passed. No changes.')
                return 0
            devices = list(records) if args.command == 'add-batch' else [canonical(args.target)]
            if not devices:
                raise Refusal('Empty batch.')
            proposed = plan(documents, index, devices, args.command == 'revoke', args.complete_missing)
            print('LOCAL plan only. Server deployment and invitation publication are separate.')
            for device in devices:
                changes = [s for s in STORES if (device in index[s]) == (args.command == 'revoke')]
                address = next((p['address'] for p in proposed['amneziawg']['amneziawg_clients']
                                if canonical(p['name']) == device), index['amneziawg'].get(device, {}).get('address', '-'))
                print(f'{device}: {"remove" if args.command == "revoke" else "add missing"} {", ".join(changes) or "nothing (already complete/absent)"}; AWG {address}')
            if args.command == 'revoke':
                known = known_invitations(protected_directory(args.output_root), devices[0])
                if known:
                    for invitation, status, receipt in known:
                        print(f'Known invitation ID: {invitation}; {status}; receipt: {receipt}')
                    print('Older/manually generated IDs may remain unknown. Removal is a separate exact-ID operation; no ciphertext is deleted by revoke.')
                else:
                    print('Published invitation IDs: unknown (no retained rollout receipt). Use retained packages and the explicit removal playbook.')
                print('Removing a link does not revoke imported profiles.')
            else:
                print('TRUSTED FAMILY: these credentials inherit Plex, JetKVM and RDP access. --trusted-family acknowledges this; it does not enforce guest isolation.')
            if documents == proposed:
                print('No credential changes.'); return 0
            if not args.apply:
                print('Preview only. Add --apply for one confirmation of the entire batch.'); return 0
            if args.command != 'revoke' and not args.trusted_family:
                raise Refusal('Explicit --trusted-family acknowledgement required; nothing written.')
            confirm()
            update(paths, documents, proposed, state, originals)
            print(f'Updated LOCAL SOPS. Encrypted originals retained under {state}. No deployment/publication.')
    except Refusal as exc:
        print(str(exc), file=sys.stderr); return 1
    except BaseException:
        print('Command failed; sensitive details suppressed. Inspect the enrollment recovery or rollout receipt before retrying.', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
