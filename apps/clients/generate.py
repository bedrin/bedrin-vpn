#!/usr/bin/env python3
"""Local packaging only: existing profile exports -> one model -> AES-GCM + Typst PDF."""
import argparse
import base64
import io
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import shutil
import subprocess
import sys
import tempfile
import uuid

from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from cryptography.hazmat.primitives.asymmetric.x25519 import X25519PrivateKey
import pikepdf
import typst

HERE = Path(__file__).resolve().parent
REPO = HERE.parent.parent
MAGIC = b'KPA1'
PUBLIC_ASSETS = ('index.html', 'portal.css', 'portal.js')


def dummy_credentials(device):
    """Fresh, independent test identities on documentation-only endpoints. Never enroll."""
    b64 = lambda value: base64.b64encode(value).decode()
    reality = X25519PrivateKey.generate()
    peer = X25519PrivateKey.generate()
    return {
        'netcup_secrets': {
            'xray_reality_private_key': base64.urlsafe_b64encode(reality.private_bytes_raw()).decode().rstrip('='),
            'xray_reality_short_id': secrets.token_hex(8),
            'xray_clients': [{'email': device, 'id': str(uuid.uuid4())}],
        },
        'cherry_secrets': {'xray_clients': [{'email': device, 'id': str(uuid.uuid4())}]},
        'amneziawg_secrets': {
            'amneziawg_header_protection_key': b64(secrets.token_bytes(32)),
            'amneziawg_server_public_key': b64(X25519PrivateKey.generate().public_key().public_bytes_raw()),
            'amneziawg_clients': [{
                'name': device, 'address': '10.203.60.2',
                'private_key': b64(peer.private_bytes_raw()),
                'public_key': b64(peer.public_key().public_bytes_raw()),
                'preshared_key': b64(secrets.token_bytes(32)),
            }],
        },
    }


def run(argv, **kwargs):
    # Never relay stdout/stderr: upstream errors may contain a full configuration.
    result = subprocess.run(argv, capture_output=True, **kwargs)
    if result.returncode:
        raise RuntimeError(f'{Path(argv[0]).name} failed; no sensitive output logged')
    return result.stdout


def protected_output(value):
    path = Path(value).expanduser()
    deliveries = REPO / '.private/deliveries'
    if not path.is_absolute() or path != path.resolve():
        raise ValueError('Use an absolute canonical output path, without symlinks')
    if path.exists() or not path.parent.is_dir():
        raise ValueError('Choose a new directory under an existing parent')
    in_repo = path == REPO or REPO in path.parents
    if (in_repo and path != deliveries and deliveries not in path.parents) or any(
        part in ('Mobile Documents', 'CloudStorage', 'iCloud Drive') for part in path.parts
    ):
        raise ValueError('Output must be outside Git/cloud storage or within .private/deliveries only')
    for parent in path.parents:
        if not parent.exists():
            continue
        mode = parent.stat().st_mode
        private = parent == REPO / '.private' or parent == deliveries or deliveries in parent.parents
        if not parent.is_dir() or (private and (mode & 0o7777 != 0o700 or parent.stat().st_uid != os.getuid())) or (
            mode & 0o022 and not (mode & 0o1000 and parent.stat().st_uid == 0)
        ):
            raise ValueError('Unsafe output parent; private delivery ancestors require 0700')
    return path


def model_from_profiles(directory, device, demo, metadata):
    greeting, label = metadata['name'], metadata['label']
    connections = []
    routes = json.loads((directory / 'routes.json').read_text())
    addresses = {'netcup': '159.195.124.38', 'cherry': '88.216.62.157', 'ovh': '57.131.201.160'}
    for route in routes:
        slug = route['backend']
        stem = route['import_name'].lower() + '-' + device
        if slug == 'ovh':
            files = [(route['import_name'] + '.conf', 'text/plain')]
            imports = {'awg': {'uri': '', 'qr': route['import_name'] + '.png'}}
        else:
            files = [(f'{stem}.json', 'application/json')]
            imports = {
                'happ': {'uri': (directory / f'{stem}.txt').read_text().strip(), 'qr': f'{stem}.png'},
                'shadowrocket': {'uri': (directory / f'{stem}-shadowrocket.txt').read_text().strip(),
                                'qr': f'{stem}-shadowrocket.png'},
            }
        for entry in imports.values():
            entry['qr_file'] = entry['qr']
            entry['qr'] = base64.b64encode((directory / entry['qr']).read_bytes()).decode()
        connections.append({
            **route, 'kind': 'awg' if slug == 'ovh' else 'xray',
            'ip': f'192.0.2.{10 + 10 * len(connections)}' if demo else addresses[slug],
            'files': [{'name': filename, 'mime': mime, 'content': (directory / filename).read_text()}
                      for filename, mime in files],
            'imports': imports,
        })
    android_happ = {'default_mode': 'selected' if device in ('mother-android', 'father-android')
                    else None, 'setup': 'manual'}
    return {'version': 1, 'demo': demo, 'device': device, 'greeting': greeting,
            'label': label, 'android_happ': android_happ, 'connections': connections}


def audit_public(public, model, key, invitation_url):
    """A narrow packaging boundary check, not a general secret scanner."""
    forbidden = [key, base64.urlsafe_b64encode(key).rstrip(b'='), invitation_url.encode()]
    for connection in model['connections']:
        forbidden.extend(f['content'].encode() for f in connection['files'])
        if connection['kind'] == 'xray':
            config = json.loads(connection['files'][0]['content'])
            forbidden.append(config['outbounds'][0]['settings']['vnext'][0]['users'][0]['id'].encode())
        else:
            forbidden.extend(line.split(' = ', 1)[1].encode() for line in
                             connection['files'][0]['content'].splitlines()
                             if line.startswith(('PrivateKey = ', 'PresharedKey = ', 'HeaderProtectionKey = ')))
    for path in public.rglob('*'):
        if path.is_symlink():
            raise ValueError('Symlinks are forbidden in public output')
        if not path.is_file():
            continue
        is_asset = path.parent == public and path.name in PUBLIC_ASSETS
        is_bundle = path.parent == public / 'invitations' and re.fullmatch(r'[A-Za-z0-9_-]{32}\.bin', path.name)
        if not (is_asset or is_bundle):
            raise ValueError('Unexpected deployable file')
        data = path.read_bytes()
        # Common assets must be identical for everyone. Short names/IDs can
        # legitimately occur in JavaScript or random ciphertext (e.g. "dima").
        if is_asset and data != (HERE / path.name).read_bytes():
            raise ValueError('Public assets differ from the common frontend')
        if any(value in data for value in forbidden):
            raise ValueError('Plaintext or key material detected in public output')
        if is_bundle and not data.startswith(MAGIC):
            raise ValueError('Invalid encrypted envelope')


def package(args):
    output = protected_output(args.output)
    metadata = json.loads(run(['bash', str(HERE / 'enroll.sh'), 'describe', args.device] +
                              (['--manifest', args.manifest] if args.manifest else [])))
    args.device = metadata['id']
    # 0700/0600 applies to temporary profiles, PDFs, screenshots and ciphertext.
    os.umask(0o077)
    output.mkdir(mode=0o700)
    try:
        public = output / 'public'
        delivery = output / 'delivery'
        public.mkdir(); delivery.mkdir(); (public / 'invitations').mkdir()
        invitation_delivery = delivery / 'invitation'; invitation_delivery.mkdir()
        offline_delivery = delivery / 'offline'; offline_delivery.mkdir()
        for name in PUBLIC_ASSETS:
            shutil.copyfile(HERE / name, public / name)
        with tempfile.TemporaryDirectory(prefix='.profiles-', dir=output) as temporary:
            temp = Path(temporary)
            profiles = temp / 'exports'
            environment = os.environ.copy()
            if args.secrets_dir:
                environment['VPN_ONBOARD_SECRETS_DIR'] = args.secrets_dir
            if args.demo:
                fixture = temp / 'dummy.json'
                fixture.write_text(json.dumps(dummy_credentials(args.device)))
                environment['VPN_ONBOARD_DEMO_FILE'] = str(fixture)
            run(['bash', str(HERE / 'export.sh'), args.device, str(profiles)] +
                (['--demo'] if args.demo else []), env=environment)
            model = model_from_profiles(profiles, args.device, args.demo, metadata)
            if args.profiles:
                target = delivery / 'profiles'; target.mkdir()
                for path in profiles.iterdir():
                    if path.name != 'routes.json' and path.suffix in ('.conf', '.json', '.txt'):
                        shutil.copyfile(path, target / path.name)
            if args.demo:
                invitation_id = secrets.token_urlsafe(24)
                key = AESGCM.generate_key(bit_length=256)
            else:
                # Credentials and invitation secrets stay in captured SOPS output,
                # never process arguments or an intermediate plaintext registry.
                registry_path = Path(args.secrets_dir or REPO / 'secrets') / 'invitations.sops.yml'
                if registry_path.is_symlink():
                    raise ValueError('Unsafe registry path')
                registry = json.loads(run(['sops', 'decrypt', '--output-type', 'json', str(registry_path)]))
                record = registry['devices'][args.device]
                if registry['pending'] and not args.batch_id == registry['pending']['id']:
                    raise ValueError('Reconcile pending sync first')
                if record['state'] != 'active' or not record['preferred']:
                    raise ValueError('Invitation unknown/revoked; no automatic reissue')
                item = next(i for i in record['invitations'] if i['id'] == record['preferred'])
                invitation_id = item['id']
                if item['status'] != 'active' or not re.fullmatch(r'[A-Za-z0-9_-]{32}', invitation_id) or not re.fullmatch(r'[A-Za-z0-9_-]{43}', item['key'] or ''):
                    raise ValueError('Invalid invitation')
                key = base64.urlsafe_b64decode(item['key'] + '=')
                if len(key) != 32:
                    raise ValueError('Invalid key length')
            nonce = secrets.token_bytes(12)
            plaintext = json.dumps(model, ensure_ascii=False, separators=(',', ':')).encode()
            aad = MAGIC + b':' + invitation_id.encode()
            ciphertext = MAGIC + nonce + AESGCM(key).encrypt(nonce, plaintext, aad)
            (public / 'invitations' / f'{invitation_id}.bin').write_bytes(ciphertext)
            fragment = base64.urlsafe_b64encode(key).decode().rstrip('=')
            invitation_url = f'{args.origin}/#i={invitation_id}&k={fragment}'
            # Deliberate casual-viewing deterrent; not a cryptographic factor.
            password = 'dima'
            # Typst receives this same normalized model via memory; no third-party packages.
            for variant in ('ios', 'android'):
                pdf_bytes = typst.compile(
                    (HERE / 'offline.typ').read_bytes(), root=str(profiles),
                    sys_inputs={'profile': json.dumps(model, ensure_ascii=False),
                                'variant': variant, 'invitation': invitation_url},
                )
                target = offline_delivery / f'guide-{variant}.pdf'
                with pikepdf.open(io.BytesIO(pdf_bytes)) as pdf:
                    pdf.save(target, encryption=pikepdf.Encryption(
                        user=password, owner=password, R=6, aes=True, metadata=True))
                with pikepdf.open(target, password=password) as pdf:
                    links = [str(a.get('/A', {}).get('/URI', ''))
                             for a in pdf.pages[0].get('/Annots', [])]
                    if not pdf.is_encrypted or pdf.encryption.bits != 256 or invitation_url not in links:
                        raise ValueError('PDF encryption or invitation annotation validation failed')
            (invitation_delivery / 'invitation.txt').write_text(invitation_url + '\n')
            audit_public(public, model, key, invitation_url)
        if args.delivery_only:
            shutil.rmtree(public)  # Regeneration is not a public-ciphertext repair.
        # Local receipt contains no fragment/key or profile contents. Written last;
        # an interrupted rollout can adopt a finished package without reissuing it.
        receipt = {'format': 2, 'device': args.device, 'invitation_id': invitation_id,
                   'batch_id': args.batch_id, 'files': {
                       str(p.relative_to(output)): hashlib.sha256(p.read_bytes()).hexdigest()
                       for p in output.rglob('*') if p.is_file()}}
        (output / 'package.json').write_text(json.dumps(receipt, sort_keys=True))
        print(f'Created protected package: {output}')
        if args.delivery_only:
            print('Private delivery only; no public files or publication. Send deliberately through E2EE, not the whole output folder.')
        else:
            print('Only public/ is deployable. Existing real invitation ciphertext is a repair candidate: publish only after explicit approval and confirming it is missing; never overwrite a live bundle.')
        print('The PDF uses the documented fixed opening password, for casual viewing only. Never log secret contents.')
    except BaseException:
        shutil.rmtree(output)
        raise


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('device')
    parser.add_argument('output')
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--demo', action='store_true', help='Dummy profiles; no SOPS or production access')
    mode.add_argument('--existing', action='store_true', help='Export existing SOPS credentials after separate approval')
    parser.add_argument('--manifest', default=str(REPO / 'devices.yml'), help='Nonsecret id/name YAML; credentials still come from SOPS')
    parser.add_argument('--secrets-dir', help='Alternative SOPS directory, primarily for isolated local tests')
    parser.add_argument('--batch-id', help=argparse.SUPPRESS)
    parser.add_argument('--profiles', action='store_true', help='Also save sensitive importable files in delivery/')
    parser.add_argument('--delivery-only', action='store_true', help='Private guides only; discard all public artifacts')
    parser.add_argument('--origin', default='https://connect.kudyablik.eu')
    args = parser.parse_args()
    from urllib.parse import urlsplit
    url = urlsplit(args.origin)
    local = url.hostname in ('localhost', '127.0.0.1') and args.demo
    if url.scheme not in (('http', 'https') if local else ('https',)) or not url.netloc or \
            url.username or url.password or url.path or url.query or url.fragment:
        parser.error('Origin must be HTTPS without credentials/path/query/fragment; HTTP localhost is demo-only')
    try:
        package(args)
    except Exception:
        # Deliberately omit traceback and exception text from profile/PDF tooling.
        print('Packaging failed; incomplete output removed. Check dependencies, output path and local exports.', file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
