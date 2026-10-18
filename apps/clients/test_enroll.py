"""Run with Ansible's Python: unittest, real SOPS/age and dummy credentials only."""
import base64
import contextlib
import copy
import io
import json
import os
from pathlib import Path
import subprocess
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch
import uuid

import enroll as e


def peer(name, address):
    private = e.X25519PrivateKey.generate()
    b64 = lambda value: base64.b64encode(value).decode()
    return {'name': name, 'address': address, 'private_key': b64(private.private_bytes_raw()),
            'public_key': b64(private.public_key().public_bytes_raw()),
            'preshared_key': b64(os.urandom(32))}


def dummy():
    labels = ['iphone', 'android', 'mother-android', 'father-android', 'vera-ipad']
    server = peer('server', '10.203.60.1')
    reality = base64.urlsafe_b64encode(os.urandom(32)).decode().rstrip('=')
    return {'netcup': {'xray_reality_private_key': reality, 'xray_reality_short_id': '1234567890abcdef',
                      'xray_clients': [{'email': d, 'id': str(uuid.uuid4())} for d in labels]},
            'cherry': {'xray_clients': [{'email': d, 'id': str(uuid.uuid4())} for d in labels]},
            'amneziawg': {'amneziawg_server_private_key': server['private_key'],
                         'amneziawg_server_public_key': server['public_key'],
                         'amneziawg_header_protection_key': base64.b64encode(os.urandom(32)).decode(),
                         'amneziawg_clients': [peer(d, f'10.203.60.{n}') for n, d in enumerate(labels, 2)]}}


class EnrollmentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        os.umask(0o077)
        cls.root = tempfile.TemporaryDirectory(prefix='vpn-enroll-tests-')
        cls.home = Path(cls.root.name).resolve()
        cls.identity = cls.home / 'age-identity.txt'
        e.run(['age-keygen', '-o', str(cls.identity)])
        cls.environment = patch.dict(os.environ, {'SOPS_AGE_KEY_FILE': str(cls.identity), 'PYTHONDONTWRITEBYTECODE': '1'})
        cls.environment.start()
        cls.recipient = e.run(['age-keygen', '-y', str(cls.identity)]).decode().strip()
        cls.original = dummy()
        cls.ciphertext = {s: cls.encrypt(d) for s, d in cls.original.items()}

    @classmethod
    def tearDownClass(cls):
        cls.environment.stop()
        cls.root.cleanup()

    @classmethod
    def encrypt(cls, document):
        return e.run(['sops', 'encrypt', '--age', cls.recipient, '--input-type', 'json', '--output-type', 'yaml', '--filename-override', 'fixture.json'],
                     json.dumps(document).encode())

    def setUp(self):
        self.directory = self.home / uuid.uuid4().hex
        self.directory.mkdir(mode=0o700)
        self.secrets = self.directory / 'secrets'; self.secrets.mkdir()
        self.state = self.directory / 'state'; self.state.mkdir()
        self.paths = {s: self.secrets / f'{s}.sops.yml' for s in e.STORES}
        for s, p in self.paths.items():
            p.write_bytes(self.ciphertext[s])
        self.registry_path = self.secrets / 'invitations.sops.yml'
        registry = {'format': 1, 'inventory': None, 'pending': None, 'completed': None, 'devices': {}}
        for device in e.validate(self.original)['netcup']:
            e.issue_invitation(registry, device)
        self.registry_path.write_bytes(self.encrypt(registry))

    def registry(self):
        return e.read_invitations(self.paths)

    def save_registry(self, registry):
        self.registry_path.write_bytes(self.encrypt(e.validate_invitations(registry)))

    def cli(self, *args, ok=True):
        result = subprocess.run([str(e.REPO / 'apps/clients/enroll.sh'), *args,
            '--secrets-dir', str(self.secrets), '--state-dir', str(self.state)],
            input=b'apply\n', capture_output=True)
        self.assertTrue((result.returncode == 0) == ok, 'CLI success/failure mismatch; tool output suppressed')
        self.assert_no_leak(result.stdout + result.stderr, self.documents())
        for record in self.registry()['devices'].values():
            for item in record['invitations']:
                if item['key']:
                    self.assertTrue(item['key'].encode() not in result.stdout + result.stderr,
                                    'Invitation key leaked; values suppressed')
        return (result.stdout + result.stderr).decode()

    def documents(self):
        return {s: e.decrypt(p) for s, p in self.paths.items()}

    def bytes(self):
        return {s: p.read_bytes() for s, p in self.paths.items()}

    def assert_no_leak(self, output, documents):
        for store, doc in documents.items():
            values = [doc[k] for k in doc if k != e.STORES[store]]
            for p in doc[e.STORES[store]]:
                values.extend(v for k, v in p.items() if k in ('id', 'private_key', 'public_key', 'preshared_key'))
            self.assertTrue(all(str(v).encode() not in output for v in values), 'Credential leaked; values suppressed')

    def test_single_idempotency_trust_and_revoke(self):
        before = self.bytes()
        self.cli('add', 'test-android')
        self.assertTrue(self.bytes() == before)
        self.cli('add', 'test-android', '--apply', ok=False)
        self.assertTrue(self.bytes() == before)
        self.cli('add', 'test-android', '--apply', '--trusted-family')
        documents = self.documents(); index = e.validate(documents)
        self.assertTrue(index['amneziawg']['test-android']['address'] == '10.203.60.7')
        self.assertTrue(index['netcup']['test-android']['id'] != index['cherry']['test-android']['id'])
        for s, field in e.STORES.items():
            self.assertTrue(documents[s][field][:-1] == self.original[s][field])
            self.assertTrue([r['recipient'] for r in e.yaml.safe_load(self.paths[s].read_bytes())['sops']['age']] ==
                            [r['recipient'] for r in e.yaml.safe_load(self.ciphertext[s])['sops']['age']])
            self.assertTrue({k:v for k,v in documents[s].items() if k != field} ==
                            {k:v for k,v in self.original[s].items() if k != field})
        after = self.bytes()
        self.cli('add', 'test-android', '--apply', '--trusted-family')
        self.assertTrue(self.bytes() == after)
        text = self.cli('revoke', 'test-android')
        self.assertTrue('Published invitation IDs: unknown' in text and self.bytes() == after)
        self.cli('revoke', 'test-android', '--apply')
        self.assertTrue(self.documents() == self.original)

    def test_batch_and_duplicate_manifest(self):
        manifest = self.directory / 'devices.yml'
        manifest.write_text('devices:\n' + ''.join(
            f'  - id: test-phone-{n}\n    name: Тест {n}\n' for n in range(10)))
        self.cli('add-batch', str(manifest), '--apply', '--trusted-family')
        index = e.validate(self.documents())
        self.assertTrue(all(len(v) == 15 for v in index.values()))
        saved = self.bytes()
        self.cli('add-batch', str(manifest), '--apply', '--trusted-family')
        self.assertTrue(self.bytes() == saved)
        manifest.write_text(manifest.read_text() + '  - id: test-phone-0\n    name: Duplicate\n')
        self.cli('add-batch', str(manifest), ok=False)
        self.assertTrue(self.bytes() == saved)
        manifest.write_text('devices: []\ndevices: []\n')
        self.cli('add-batch', str(manifest), ok=False)

    def test_partial_completion_preserves_existing(self):
        partial = copy.deepcopy(self.original)
        partial['cherry']['xray_clients'] = [p for p in partial['cherry']['xray_clients'] if p['email'] != 'iphone']
        self.paths['cherry'].write_bytes(self.encrypt(partial['cherry']))
        saved = self.bytes()
        text = self.cli('add', 'dmitry-travel-iphone', '--apply', '--trusted-family', ok=False)
        self.assertTrue('--complete-missing' in text and self.bytes() == saved)
        self.cli('add', 'dmitry-travel-iphone', '--complete-missing', '--apply', '--trusted-family')
        self.assertTrue(self.paths['netcup'].read_bytes() == saved['netcup'])
        self.assertTrue(self.paths['amneziawg'].read_bytes() == saved['amneziawg'])
        self.assertTrue(e.validate(self.documents())['cherry']['dmitry-travel-iphone']['email'] == 'iphone')

    def test_collisions_and_filename_safety(self):
        for kind in ('address', 'uuid', 'psk', 'label', 'public'):
            d = copy.deepcopy(self.original)
            if kind == 'address':
                d['amneziawg']['amneziawg_clients'][1]['address'] = d['amneziawg']['amneziawg_clients'][0]['address']
            elif kind == 'uuid':
                d['cherry']['xray_clients'][0]['id'] = d['netcup']['xray_clients'][0]['id']
            elif kind == 'psk':
                d['amneziawg']['amneziawg_clients'][1]['preshared_key'] = d['amneziawg']['amneziawg_clients'][0]['preshared_key']
            elif kind == 'public':
                d['amneziawg']['amneziawg_clients'][1]['public_key'] = d['amneziawg']['amneziawg_clients'][0]['public_key']
            else:
                d['netcup']['xray_clients'].append(copy.deepcopy(d['netcup']['xray_clients'][0]))
            with self.assertRaises(e.Refusal):
                e.validate(d)
        for bad in ('../oops', 'Bad-ID', '/tmp/id', 'a\nsecret'):
            self.cli('add', bad, ok=False)

    def test_pool_exhaustion(self):
        d = copy.deepcopy(self.original)
        d['amneziawg']['amneziawg_clients'] = [peer(f'full-{n}', f'10.203.60.{n}') for n in range(2, 255)]
        with self.assertRaises(e.Refusal):
            e.plan(d, e.validate(d), ['test-android'])

    def test_ordinary_failed_write_rolls_back(self):
        proposed = e.plan(self.original, e.validate(self.original), ['test-android'])
        before = self.bytes(); replace = os.replace; count = 0
        def fail_second(src, dst):
            nonlocal count
            if Path(dst) in self.paths.values():
                count += 1
                if count == 2:
                    raise OSError('simulated write failure')
            return replace(src, dst)
        with patch.object(e.os, 'replace', side_effect=fail_second), self.assertRaises(OSError):
            e.update(self.paths, self.original, proposed, self.state, before)
        self.assertTrue(self.bytes() == before and not (self.state / 'pending').exists())

    def test_staging_error_and_external_edit(self):
        proposed = e.plan(self.original, e.validate(self.original), ['test-android'])
        before = self.bytes(); original_run = e.run
        def fail_set(argv, data=None):
            if argv[:2] == ['sops', 'encrypt']:
                raise e.Refusal('sops failed; sensitive tool output suppressed')
            return original_run(argv, data)
        with patch.object(e, 'run', side_effect=fail_set), self.assertRaises(e.Refusal):
            e.update(self.paths, self.original, proposed, self.state, before)
        self.assertTrue(self.bytes() == before and not (self.state / 'pending').exists())
        self.paths['cherry'].write_bytes(before['cherry'] + b'\n')
        edited = self.bytes()
        with self.assertRaises(e.Refusal):
            e.update(self.paths, self.original, proposed, self.state, before)
        self.assertTrue(self.bytes() == edited)

    def test_plaintext_tool_output_is_rejected_before_staging(self):
        before = self.bytes()
        proposed = e.plan(self.original, e.validate(self.original), ['test-android'])
        original_run = e.run
        def plaintext(argv, data=None):
            if argv[:2] == ['sops', 'encrypt']:
                return data
            return original_run(argv, data)
        with patch.object(e, 'run', side_effect=plaintext), self.assertRaises(e.Refusal):
            e.update(self.paths, self.original, proposed, self.state, before)
        self.assertTrue(self.bytes() == before and not (self.state / 'pending').exists())

    def test_interrupted_commit_recovers_and_blocks_other_commands(self):
        before = self.bytes()
        proposed = e.plan(self.original, e.validate(self.original), ['test-android'])
        pid = os.fork()
        if pid == 0:
            replace = os.replace
            def interrupt(src, dst):
                replace(src, dst)
                if Path(dst) == self.paths['netcup']:
                    os._exit(73)
            e.os.replace = interrupt
            try:
                e.update(self.paths, self.original, proposed, self.state, before)
            except BaseException:
                os._exit(75)
            os._exit(74)
        _, status = os.waitpid(pid, 0)
        self.assertTrue(os.waitstatus_to_exitcode(status) == 73)
        self.assertTrue(self.paths['netcup'].read_bytes() != before['netcup'])
        self.cli('list', ok=False)
        self.cli('recover')
        self.cli('recover', '--apply')
        self.assertTrue(self.bytes() == before and not (self.state / 'pending').exists())

    def test_interrupted_preparation_and_stdin_only_encryption(self):
        (self.state / 'pending').mkdir()
        self.cli('recover', '--apply')
        self.assertTrue(not (self.state / 'pending').exists())
        calls = []; original_run = e.run
        def capture(argv, data=None):
            if argv[:2] == ['sops', 'encrypt']:
                calls.append(argv)
                self.assertTrue('--input-type' in argv and data is not None)
            return original_run(argv, data)
        proposed = e.plan(self.original, e.validate(self.original), [f'test-{n}-android' for n in range(10)])
        with patch.object(e, 'run', side_effect=capture):
            e.update(self.paths, self.original, proposed, self.state, self.bytes())
        self.assertTrue(len(calls) == 3)
        self.assertTrue(all(p.stat().st_mode & 0o777 == 0o600 for p in self.paths.values()))
        self.assertTrue(all(p.stat().st_mode & 0o077 == 0 for p in self.state.rglob('*') if p.is_file()))
        self.assertTrue(all(v.encode() not in b' '.join(' '.join(a).encode() for a in calls)
                            for d in proposed.values() for p in d[next(k for k in d if k.endswith('_clients'))]
                            for k,v in p.items() if k in ('id', 'private_key', 'preshared_key')))

    def test_generic_error_output(self):
        result = subprocess.run(['sops', 'set', '--help'], capture_output=True)
        self.assertTrue(result.returncode == 0)
        output = io.StringIO()
        with patch.object(e, 'decrypt', side_effect=RuntimeError('DO_NOT_PRINT_THIS_SECRET')), \
             patch.object(e.sys, 'argv', ['enroll.py', 'list', '--secrets-dir', str(self.secrets), '--state-dir', str(self.state)]), \
             contextlib.redirect_stderr(output):
            self.assertTrue(e.main() == 1)
        self.assertTrue('DO_NOT_PRINT_THIS_SECRET' not in output.getvalue())

    def test_upstream_server_configuration_and_awg_public_key(self):
        documents = e.plan(self.original, e.validate(self.original), ['test-android'])
        for store in ('netcup', 'cherry', 'amneziawg'):
            destination = self.directory / ('awg0.conf' if store == 'amneziawg' else store + '.json')
            template = {'netcup': 'xray.json.j2', 'cherry': 'cherry-xray.json.j2',
                        'amneziawg': 'amneziawg-server.conf.j2'}[store]
            args = {'src': str(e.REPO / 'playbooks/templates' / template),
                    'dest': str(destination), 'mode': '0600'}
            if store != 'amneziawg':
                args['validate'] = 'xray run -test -config %s'
            variables = dict(documents[store], ansible_host='192.0.2.10', ansible_facts={
                'all_ipv4_addresses': ['192.0.2.10'], 'all_ipv6_addresses': []})
            command = ['ansible', 'localhost', '-i', 'localhost,', '-c', 'local', '-m',
                       'ansible.builtin.template', '-a', json.dumps(args)]
            if store != 'amneziawg':
                command.extend(['-e', '@' + str(e.REPO / f'inventory/group_vars/{store}.yml')])
            command.extend(['-e', '@/dev/stdin'])
            result = e.run(command, json.dumps(variables).encode())
            self.assert_no_leak(result, documents)
        image = json.loads(e.run(['docker', 'compose', '-f', str(e.REPO / 'apps/amneziawg/compose.yml'),
                                  'config', '--format', 'json']))['services']['amneziawg']['image']
        p = documents['amneziawg']['amneziawg_clients'][-1]
        actual = e.run(['docker', 'run', '--rm', '--pull=never', '-i', '--platform=linux/amd64',
                        '--network=none', '--cap-drop=ALL', '--entrypoint=awg', image, 'pubkey'],
                       p['private_key'].encode()).decode().strip()
        self.assertTrue(actual == p['public_key'], 'Upstream AWG keypair mismatch; values suppressed')
        # Same upstream UAPI validation as the deployment task, in an isolated local namespace.
        script = """amneziawg-go -f verify0 >/dev/null 2>&1 &
        awg_pid=$!; trap 'kill "$awg_pid" 2>/dev/null || true' EXIT
        for attempt in {1..50}; do
          [ -S /run/amneziawg/verify0.sock ] && break
          kill -0 "$awg_pid"; sleep 0.1
        done
        awg setconf verify0 <(awg-quick strip /config/awg0.conf)
        """
        e.run(['docker', 'run', '--rm', '--pull=never', '--platform=linux/amd64', '--network=none',
               '--cap-drop=ALL', '--cap-add=NET_ADMIN', '--device=/dev/net/tun', '--read-only',
               '--tmpfs=/run', '--tmpfs=/tmp', '--security-opt=no-new-privileges:true',
               '--mount', f'type=bind,src={self.directory / "awg0.conf"},dst=/config/awg0.conf,readonly',
               '--entrypoint=/bin/bash', image, '-ec', script])

    def test_portal_pdf_and_native_profiles(self):
        manifest = self.directory / 'devices.yml'
        manifest.write_text('devices:\n  - id: test-tablet\n    name: Тест\n')
        self.cli('add-batch', str(manifest), '--apply', '--trusted-family')
        registry = self.registry(); e.issue_invitation(registry, 'test-tablet'); self.save_registry(registry)
        output = self.directory / 'package'
        result = subprocess.run([str(e.REPO / '.venv/bin/python'), str(e.REPO / 'apps/clients/generate.py'),
            'test-tablet', str(output), '--existing', '--manifest', str(manifest),
            '--secrets-dir', str(self.secrets), '--profiles'], capture_output=True)
        self.assertTrue(result.returncode == 0, 'Packaging failed; sensitive output suppressed')
        self.assert_no_leak(result.stdout + result.stderr, self.documents())
        # Compare against the unchanged native templates using the original
        # provider labels. Only display remarks/fragments/filenames may differ.
        from urllib.parse import urlsplit, parse_qs
        routes = e.yaml.safe_load((e.REPO / 'apps/clients/routes.yml').read_text())['client_routes']
        documents = self.documents(); index = e.validate(documents)
        hosts = e.yaml.safe_load((e.REPO / 'inventory/hosts.yml').read_text())['all']['children']
        def render(source, destination, variables):
            e.run(['ansible', 'localhost', '-i', 'localhost,', '-c', 'local', '-m', 'ansible.builtin.template',
                   '-a', json.dumps({'src': str(e.REPO / 'playbooks/templates' / source),
                                    'dest': str(destination), 'mode': '0600'}), '-e', '@/dev/stdin'],
                  json.dumps(variables).encode())
        for route, old_name in zip(routes[:2], ('Netcup', 'Cherry')):
            store = route['backend']; group = e.yaml.safe_load((e.REPO / f'inventory/group_vars/{store}.yml').read_text())
            item = {'name': old_name, 'uuid': index[store]['test-tablet']['id'],
                    'host': hosts['netcup']['hosts']['vpn-netcup']['ansible_host'] if store == 'netcup' else group['cherry_domain'],
                    'port': 443, 'path': group['xray_xhttp_path'], 'security': 'reality' if store == 'netcup' else 'tls',
                    'sni': group['xray_reality_server_name'] if store == 'netcup' else group['cherry_domain']}
            if store == 'netcup':
                private = base64.urlsafe_b64decode(documents[store]['xray_reality_private_key']+'=')
                item.update(public_key=base64.urlsafe_b64encode(e.X25519PrivateKey.from_private_bytes(private).public_key().public_bytes_raw()).decode().rstrip('='),
                            short_id=documents[store]['xray_reality_short_id'])
            variables = {'item': item, 'device': 'test-tablet', 'fingerprint': 'hellochrome_131'}
            stem = route['import_name'].lower() + '-test-tablet'
            for template, suffix in [('client-xray.json.j2', '.json'), ('client-vless.txt.j2', '.txt'),
                                     ('client-shadowrocket.txt.j2', '-shadowrocket.txt')]:
                before = self.directory / (store + suffix)
                render(template, before, variables)
                actual = (output / 'delivery/profiles' / (stem + suffix)).read_text().strip()
                original = before.read_text().strip()
                if suffix == '.json':
                    old, new = json.loads(original), json.loads(actual)
                    self.assertTrue(new.pop('remarks') == route['import_name']+'-test-tablet')
                    old.pop('remarks'); self.assertTrue(old == new, 'Xray settings changed beyond display metadata')
                elif suffix == '.txt':
                    old, new = urlsplit(original), urlsplit(actual)
                    self.assertTrue(new.fragment == route['import_name']+'-test-tablet')
                    self.assertTrue(old._replace(fragment='') == new._replace(fragment=''), 'VLESS transport changed')
                else:
                    old, new = urlsplit(original), urlsplit(actual)
                    old_query, new_query = parse_qs(old.query), parse_qs(new.query)
                    self.assertTrue(new_query.pop('remarks') == [route['import_name']+'-test-tablet'])
                    old_query.pop('remarks')
                    self.assertTrue(old.netloc == new.netloc and old_query == new_query, 'Shadowrocket transport changed')
        before_awg = self.directory / 'before-awg.conf'
        render('amneziawg-client.conf.j2', before_awg, {'item': index['amneziawg']['test-tablet'],
            **{k: v for k,v in documents['amneziawg'].items() if k != 'amneziawg_clients'}})
        self.assertTrue(before_awg.read_bytes() == (output / 'delivery/profiles/Gandalf.conf').read_bytes(),
                        'AWG configuration bytes changed')
        # Use the already installed packaging environment to inspect AES-GCM/PDF in memory.
        check = '''
import base64,json,sys, pathlib,pikepdf
from cryptography.hazmat.primitives.ciphers.aead import AESGCM
from urllib.parse import urlsplit,parse_qs
p=pathlib.Path(sys.argv[1]); f=parse_qs(urlsplit((p/'delivery/invitation/invitation.txt').read_text().strip()).fragment)
i=f['i'][0]; k=base64.urlsafe_b64decode(f['k'][0]+'='); b=(p/'public/invitations'/f'{i}.bin').read_bytes()
m=json.loads(AESGCM(k).decrypt(b[4:16], b[16:], b'KPA1:'+i.encode()))
assert m['device']=='test-tablet' and 'platform' not in m and m['greeting']=='Тест' and m['android_happ'] is not None
assert [c['backend'] for c in m['connections']]==['netcup','cherry','ovh']
assert [c['name'] for c in m['connections']]==['Фродо','Бильбо','Гэндальф']
assert [c['import_name'] for c in m['connections']]==['Frodo','Bilbo','Gandalf']
assert m['connections'][2]['files'][0]['name']=='Gandalf.conf'
# Re-encode each original payload with upstream qrencode, without payload argv/logs.
import subprocess,tempfile
with tempfile.TemporaryDirectory(dir=p) as temporary:
 for c in m['connections']:
  for imported in c['imports'].values():
   payload=c['files'][0]['content'] if c['kind']=='awg' else imported['uri']
   target=pathlib.Path(temporary)/'expected.png'
   result=subprocess.run(['qrencode','-8','-l','M','-s','8','-m','4','-o',str(target)],input=payload.encode(),capture_output=True)
   assert result.returncode==0 and target.read_bytes()==base64.b64decode(imported['qr'])
awg=m['connections'][2]['files'][0]['content']; assert 'MTU = 1280' in awg and 'fd7c:203:60::7/128' in awg
u=[json.loads(c['files'][0]['content'])['outbounds'][0]['settings']['vnext'][0]['users'][0]['id'] for c in m['connections'][:2]]
assert u[0]!=u[1]
for a in (p/'public').rglob('*'):
 if a.is_file(): assert k not in a.read_bytes() and all(x.encode() not in a.read_bytes() for x in u)
qr_sets=[]
for variant in ('ios','android'):
 with pikepdf.open(p/f'delivery/offline/guide-{variant}.pdf',password='dima') as pdf:
  assert pdf.is_encrypted and pdf.encryption.bits==256
  assert all(float(pdf.pages[i].mediabox[2])<300 for i in (0,1)) and float(pdf.pages[2].mediabox[2])>500
  links=[str(a.get('/A',{}).get('/URI','')) for a in pdf.pages[0].get('/Annots',[])]
  assert (p/'delivery/invitation/invitation.txt').read_text().strip() in links
  if variant=='android': assert any('happ-android/releases/latest' in link for link in links) and any('play.google.com' in link for link in links)
  all_links=[str(a.get('/A',{}).get('/URI','')) for page in pdf.pages for a in page.get('/Annots',[])]
  assert all(c['imports']['shadowrocket']['uri'] in all_links for c in m['connections'][:2])
  # Happ's raw VLESS URI is selectable text/QR, never an app-dispatch hyperlink.
  assert all(c['imports']['happ']['uri'] not in all_links for c in m['connections'][:2])
  assert not any(link.startswith('happ://') for link in all_links)
  assert all(any(source in link for link in all_links) for source in ('apps.apple.com','play.google.com','happ-desktop','amneziawg-windows-client'))
  import hashlib
  images={hashlib.sha256(im.read_bytes()).hexdigest() for page in pdf.pages for im in page.images.values()}
  assert len(images)>=5
  qr_sets.append(images)
assert qr_sets[0]==qr_sets[1]
assert 'platform' not in m
for a in p.rglob('*'): assert a.stat().st_mode & 0o077 == 0
'''
        check_result = subprocess.run([str(e.REPO / '.venv/bin/python'), '-c', check, str(output)], capture_output=True)
        self.assertTrue(check_result.returncode == 0, 'Package boundary/crypto check failed; values suppressed')
        manifest.write_text('devices:\n  - id: q\n    name: dima\n')
        demo = self.directory / 'android-demo'
        result = subprocess.run([str(e.REPO / '.venv/bin/python'), str(e.REPO / 'apps/clients/generate.py'),
            'q', str(demo), '--demo', '--manifest', str(manifest)], capture_output=True)
        self.assertTrue(result.returncode == 0, 'Android demo packaging failed; output suppressed')
        android_check = check.replace("m['device']=='test-tablet' and 'platform' not in m", "m['device']=='q' and 'platform' not in m")
        android_check = android_check.replace("m['greeting']=='Тест'", "m['greeting']=='dima'")
        android_check = android_check.replace("m['android_happ'] is not None", "m['android_happ'] is not None").replace('::7/128', '::2/128')
        result = subprocess.run([str(e.REPO / '.venv/bin/python'), '-c', android_check, str(demo)], capture_output=True)
        self.assertTrue(result.returncode == 0, 'Android model/crypto/PDF check failed; output suppressed')

    def rollout_fixture(self):
        """Replace every remote/generator process; real SOPS remains dummy-only."""
        assets = self.directory / 'apps/clients'; assets.mkdir(parents=True)
        for name in ('index.html', 'portal.css', 'portal.js'):
            (assets / name).write_bytes((e.REPO / 'apps/clients' / name).read_bytes())
        root = self.home / ('access-' + uuid.uuid4().hex)
        state = self.home / ('state-' + uuid.uuid4().hex)
        manifest = self.directory / 'devices.yml'
        manifest.write_text('devices:\n  - id: mother-android\n    name: Мама\n  - id: father-android\n    name: Папа\n')
        args = SimpleNamespace(output_root=str(root), target=str(manifest), apply=True)
        self.remote = {s: False for s in e.STORES}
        self.deployed_hashes = {}
        self.calls = []; self.fail_at = None; self.fail_after_generation = False
        self.public_ciphertexts = {}

        def command(argv, *, allow_failure=False):
            self.calls.append(argv)
            if '--syntax-check' in argv or argv[1] == '-c':
                return True
            if Path(argv[0]).name == 'ansible-playbook':
                playbook = Path(argv[3]).stem
                host = argv[argv.index('--limit') + 1]
                store = {'vpn-netcup': 'netcup', 'vpn-cherry': 'cherry', 'apps-ovh': 'amneziawg'}[host]
                if playbook == 'clients-rollout':
                    if argv[argv.index('--tags') + 1] == 'verify':
                        ready = self.remote[store] and self.deployed_hashes.get(store) == e.digest(self.paths[store].read_bytes())
                        if not ready and not allow_failure:
                            raise e.Refusal('Verification failed.')
                        return ready
                    self.remote[store] = True
                    self.deployed_hashes[store] = e.digest(self.paths[store].read_bytes())
                elif playbook in e.STORES:
                    if self.fail_at == store:
                        raise RuntimeError('SECRET_TOOL_DIAGNOSTIC')
                    if store != 'amneziawg':
                        self.remote[store] = True
                        self.deployed_hashes[store] = e.digest(self.paths[store].read_bytes())
                elif playbook == 'clients-site':
                    if self.fail_at == 'publication':
                        raise RuntimeError('SECRET_TOOL_DIAGNOSTIC')
                    source = next(json.loads(a)['clients_public_dir'] for a in argv if a.startswith('{'))
                    self.public_ciphertexts.update({p.stem: p.read_bytes() for p in (Path(source)/'invitations').glob('*.bin')})
                return True
            device, output = argv[2], Path(argv[3]); output.mkdir()
            public = output / 'public'; (public / 'invitations').mkdir(parents=True)
            for name in ('index.html', 'portal.css', 'portal.js'):
                (public / name).write_bytes((assets / name).read_bytes())
            invitation = e.preferred_invitation(self.registry(), device)['id']
            (public / 'invitations' / (invitation + '.bin')).write_bytes(b'KPA1' + os.urandom(128))
            for name, content in [('invitation/invitation.txt', b'SECRET_DUMMY_URL_FRAGMENT'),
                                  ('offline/guide-ios.pdf', b'SECRET_DUMMY_PDF'), ('offline/guide-android.pdf', b'SECRET_DUMMY_PDF')]:
                destination = output / 'delivery' / name
                destination.parent.mkdir(parents=True, exist_ok=True); destination.write_bytes(content)
            receipt = {'format': 2, 'device': device, 'invitation_id': invitation,
                       'batch_id': argv[argv.index('--batch-id') + 1],
                       'files': {str(p.relative_to(output)): e.digest(p.read_bytes()) for p in output.rglob('*') if p.is_file()}}
            (output / 'package.json').write_text(json.dumps(receipt))
            if self.fail_after_generation:
                raise RuntimeError('Interrupted after finished package, before receipt adoption')
            return True
        return args, e.manifest(manifest), state, root, command

    def invoke_rollout(self, args, records, state, command, *, fails=False):
        output = io.StringIO()
        with patch.object(e, 'REPO', self.directory), patch.object(e, 'rollout_command', side_effect=command), \
             patch.object(e, 'public_ciphertext', side_effect=lambda i: self.public_ciphertexts.get(i)), \
             patch('builtins.input', return_value='apply') as confirmation, \
             contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            if fails:
                with self.assertRaises(e.Refusal):
                    e.rollout(args, records, self.paths, state)
            else:
                e.rollout(args, records, self.paths, state)
        text = output.getvalue()
        self.assert_no_leak(text.encode(), self.documents())
        self.assertTrue(all(secret not in text for secret in ('SECRET_TOOL_DIAGNOSTIC', 'SECRET_DUMMY_URL_FRAGMENT', 'SECRET_DUMMY_PDF')))
        return text, confirmation.call_count

    def rollout_counts(self):
        deployments = [a for a in self.calls if Path(a[0]).name == 'ansible-playbook' and '--syntax-check' not in a and Path(a[3]).stem in e.STORES]
        generated = [a for a in self.calls if Path(a[0]).name != 'ansible-playbook' and a[1] != '-c']
        published = [a for a in self.calls if Path(a[0]).name == 'ansible-playbook' and '--syntax-check' not in a and Path(a[3]).stem == 'clients-site']
        return len(deployments), len(generated), len(published)

    def test_rollout_read_only_missing_and_unsafe_output(self):
        args, records, state, root, command = self.rollout_fixture()
        args.apply = False
        before = self.bytes()
        text, prompts = self.invoke_rollout(args, records, state, command)
        self.assertIn('Read-only LOCAL plan', text)
        self.assertTrue(not root.exists() and not state.exists() and not self.calls and prompts == 0)
        self.assertTrue(before == self.bytes())
        cli_text = self.cli('rollout', args.target, '--output-root', str(root))
        self.assertIn('Read-only LOCAL plan', cli_text)
        self.assertTrue(not root.exists() and not (self.state / 'lock').exists())
        records['missing-android'] = {'id': 'missing-android', 'name': 'Тест'}
        self.invoke_rollout(args, records, state, command, fails=True)
        self.assertTrue(not self.calls and not root.exists())
        args.output_root = str(self.directory / 'unsafe')
        self.invoke_rollout(args, records, state, command, fails=True)

    def test_rollout_success_idempotence_and_local_invitation_mapping(self):
        args, records, state, root, command = self.rollout_fixture()
        text, prompts = self.invoke_rollout(args, records, state, command)
        self.assertEqual(prompts, 1)
        self.assertEqual(self.rollout_counts(), (3, 2, 1))
        receipt_path = next(root.glob('*/rollout.json'))
        journal = json.loads(receipt_path.read_text()); batch = receipt_path.parent
        self.assertTrue(journal['published'] and len(journal['packages']) == 2)
        snapshots = {str(p): p.read_bytes() for p in root.rglob('*') if p.is_file()}
        self.invoke_rollout(args, records, state, command)
        self.assertEqual(self.rollout_counts(), (3, 2, 1))
        self.assertTrue(all(Path(p).read_bytes() == data for p, data in snapshots.items()))
        self.assertTrue(all(p.stat().st_mode & 0o077 == 0 for p in root.rglob('*')))
        self.assertEqual({p.name for p in (batch / 'mother-android').iterdir()}, {'invitation.txt', 'guide-ios.pdf', 'guide-android.pdf'})
        public = batch / '.staging/public'
        self.assertEqual(len(list((public / 'invitations').glob('*.bin'))), 2)
        self.assertTrue(all(b'SECRET_DUMMY' not in p.read_bytes() for p in public.rglob('*') if p.is_file()))
        known = e.known_invitations(root, 'mother-android')
        self.assertTrue(len(known) == 1 and known[0][1] == 'published')
        self.assertTrue('--tags' in next(a for a in self.calls if len(a) > 3 and Path(a[3]).stem == 'netcup' and '--syntax-check' not in a))

    def test_rollout_server_failure_blocks_publication_and_resumes(self):
        args, records, state, root, command = self.rollout_fixture()
        self.fail_at = 'cherry'
        text, _ = self.invoke_rollout(args, records, state, command, fails=True)
        self.assertIn('Safe retry:', text); self.assertIn('NOT rolled back', text)
        self.assertEqual(self.rollout_counts(), (2, 0, 0))
        journal = json.loads(next(root.glob('*/rollout.json')).read_text())
        self.assertFalse(journal['published']); self.assertEqual(journal['servers']['netcup'], 'verified')
        self.fail_at = None
        self.invoke_rollout(args, records, state, command)
        self.assertEqual(self.rollout_counts(), (4, 2, 1))  # Netcup not redeployed.

    def test_rollout_interrupted_generation_and_publication_retry(self):
        args, records, state, root, command = self.rollout_fixture()
        self.fail_after_generation = True
        self.invoke_rollout(args, records, state, command, fails=True)
        self.assertEqual(self.rollout_counts(), (3, 1, 0))
        self.fail_after_generation = False; self.fail_at = 'publication'
        self.invoke_rollout(args, records, state, command, fails=True)
        self.assertEqual(self.rollout_counts(), (3, 2, 1))  # Adopt complete interrupted package.
        self.fail_at = None
        self.invoke_rollout(args, records, state, command)
        self.assertEqual(self.rollout_counts(), (3, 2, 2))  # Same IDs; one additive retry.
        self.paths['netcup'].write_bytes(self.encrypt(self.original['netcup']))
        self.invoke_rollout(args, records, state, command, fails=True)
        self.assertEqual(self.rollout_counts(), (3, 2, 2))  # Changed inputs never reuse stale packages.

    def test_rollout_delivery_tamper_refuses_overwrite_or_publication(self):
        args, records, state, root, command = self.rollout_fixture()
        self.fail_at = 'publication'
        self.invoke_rollout(args, records, state, command, fails=True)
        batch = next(root.glob('*/rollout.json')).parent
        destination = batch / 'mother-android/invitation.txt'
        destination.write_text('Owner edited file')
        self.fail_at = None
        self.invoke_rollout(args, records, state, command, fails=True)
        self.assertEqual(destination.read_text(), 'Owner edited file')
        self.assertEqual(self.rollout_counts(), (3, 2, 1))

    def test_rollout_local_preflight_failure_never_contacts_a_host(self):
        args, records, state, root, command = self.rollout_fixture()
        def fail(argv, **kwargs):
            self.calls.append(argv)
            raise RuntimeError('SECRET_TOOL_DIAGNOSTIC')
        text, prompts = self.invoke_rollout(args, records, state, fail, fails=True)
        self.assertEqual(prompts, 1)
        self.assertIn('Stopped at preflight', text)
        self.assertFalse(any('--limit' in argv for argv in self.calls))

    def test_rollout_final_awg_verification_failure_blocks_every_package(self):
        args, records, state, root, command = self.rollout_fixture()
        def fail(argv, **kwargs):
            if '--limit' in argv and argv[argv.index('--limit') + 1] == 'apps-ovh' and '--tags' in argv and argv[argv.index('--tags') + 1] == 'verify':
                self.calls.append(argv)
                if not kwargs.get('allow_failure'):
                    raise RuntimeError('SECRET_TOOL_DIAGNOSTIC')
                return False
            return command(argv, **kwargs)
        self.invoke_rollout(args, records, state, fail, fails=True)
        self.assertEqual(self.rollout_counts(), (3, 0, 0))
        journal = json.loads(next(root.glob('*/rollout.json')).read_text())
        self.assertFalse(journal['published'])
        self.assertEqual(journal['servers']['amneziawg'], 'pending')

    def inventory(self, args, records):
        Path(args.target).write_text(e.yaml.safe_dump({'devices': list(records.values())}, allow_unicode=True))

    def all_records(self):
        return {d: {'id': d, 'name': e.describe(d, {})['name']}
                for d in e.validate(self.original)['netcup']}

    def invoke_sync(self, args, records, state, command, *, fails=False, remove=None, confirm_removals=True):
        output = io.StringIO()
        answers = ['apply', 'REMOVE ' + ' '.join(sorted(set(self.all_records()) - set(records)))]
        if (state / 'sync.json').exists():
            before = json.loads((state / 'sync.json').read_text())['devices']
            answers[1] = 'REMOVE ' + ' '.join(sorted(set(before) - set(records)))
        elif self.registry()['inventory'] is not None:
            answers[1] = 'REMOVE ' + ' '.join(sorted(set(self.registry()['inventory']) - set(records)))
        if not confirm_removals:
            answers[1] = 'no'
        with patch.object(e, 'REPO', self.directory), patch.object(e, 'rollout_command', side_effect=command), \
             patch.object(e, 'public_ciphertext', side_effect=lambda i: self.public_ciphertexts.get(i)), \
             patch.object(e, 'remove_invitation', side_effect=remove) as removal, \
             patch('builtins.input', side_effect=answers) as confirmation, \
             contextlib.redirect_stdout(output), contextlib.redirect_stderr(output):
            if fails:
                with self.assertRaises(e.Refusal) as error:
                    e.sync_devices(args, records, self.paths, state)
                print(str(error.exception))
            else:
                e.sync_devices(args, records, self.paths, state)
        text = output.getvalue()
        self.assert_no_leak(text.encode(), self.documents())
        self.assertNotIn('SECRET_TOOL_DIAGNOSTIC', text)
        return text, confirmation.call_count, removal.call_count

    def test_sync_bootstrap_is_complete_and_non_destructive(self):
        args, records, state, root, command = self.rollout_fixture()
        # An incomplete first manifest never authorizes removal of the omitted family.
        self.invoke_sync(args, records, state, command, fails=True)
        self.assertFalse(state.exists()); self.assertFalse(self.calls)
        records = self.all_records(); self.inventory(args, records)
        args.apply = False
        before = self.bytes()
        self.invoke_sync(args, records, state, command)
        self.assertFalse(state.exists()); self.assertFalse(root.exists())
        args.apply = True
        text, prompts, _ = self.invoke_sync(args, records, state, command)
        self.assertEqual(prompts, 1); self.assertFalse(self.calls)
        self.assertTrue(before == self.bytes())
        self.assertEqual(json.loads((state / 'sync.json').read_text())['devices'], records)
        self.assertIn('Durable SOPS baseline established', text)

    def test_sync_add_rename_remove_and_unchanged_credentials(self):
        args, _, state, root, command = self.rollout_fixture()
        records = self.all_records(); self.inventory(args, records)
        self.invoke_sync(args, records, state, command)
        records['test-device'] = {'id': 'test-device', 'name': 'Тест'}
        self.inventory(args, records)
        _, prompts, _ = self.invoke_sync(args, records, state, command)
        self.assertEqual(prompts, 1); self.assertEqual(self.rollout_counts(), (3, 1, 1))
        enrolled = self.bytes(); docs = self.documents()
        for s, field in e.STORES.items():
            self.assertEqual(docs[s][field][:-1], self.original[s][field])
        records['test-device']['name'] = 'Новое имя'; self.inventory(args, records)
        self.invoke_sync(args, records, state, command)
        self.assertEqual(enrolled, self.bytes()); self.assertEqual(self.rollout_counts(), (3, 2, 1))
        self.assertEqual(len(e.known_invitations(root, 'test-device')), 2)
        del records['test-device']; self.inventory(args, records)
        self.invoke_sync(args, records, state, command, fails=True, confirm_removals=False)
        self.assertEqual(enrolled, self.bytes())
        text, prompts, removals = self.invoke_sync(args, records, state, command)
        self.assertEqual(prompts, 2); self.assertEqual(removals, 1)
        self.assertEqual(self.rollout_counts(), (6, 2, 1))
        self.assertEqual(self.documents(), self.original)
        self.assertIn('removals VERIFIED', text)
        self.assertFalse((state / 'sync-pending.json').exists())

    def test_sync_failed_deployment_retry_never_rotates(self):
        args, _, state, root, command = self.rollout_fixture()
        records = self.all_records(); self.inventory(args, records)
        self.invoke_sync(args, records, state, command)
        records['test-device'] = {'id': 'test-device', 'name': 'Тест'}; self.inventory(args, records)
        self.fail_at = 'cherry'
        text, _, _ = self.invoke_sync(args, records, state, command, fails=True)
        self.assertIn('Safe retry:', text)
        self.assertEqual(self.rollout_counts(), (2, 0, 0))
        enrolled = self.bytes()
        invitation = copy.deepcopy(e.preferred_invitation(self.registry(), 'test-device'))
        self.fail_at = None
        self.invoke_sync(args, records, state, command)
        self.assertEqual(enrolled, self.bytes()); self.assertEqual(self.rollout_counts(), (4, 1, 1))
        after = e.preferred_invitation(self.registry(), 'test-device')
        self.assertTrue((invitation['id'], invitation['key']) == (after['id'], after['key']))
        calls = len(self.calls)
        self.invoke_sync(args, records, state, command)
        self.assertEqual(calls, len(self.calls))

    def test_sync_missing_receipts_mass_removal_and_incomplete_rollout_block(self):
        args, _, state, root, command = self.rollout_fixture()
        records = self.all_records(); self.inventory(args, records)
        self.invoke_sync(args, records, state, command)
        before = self.bytes()
        registry = self.registry(); registry['devices'].pop('mother-android'); self.save_registry(registry)
        removed = dict(records); del removed['mother-android']; self.inventory(args, removed)
        text, prompts, _ = self.invoke_sync(args, removed, state, command, fails=True)
        self.assertIn('mother-android', text); self.assertEqual(prompts, 0)
        removed = {d: records[d] for d in list(records)[:2]}; self.inventory(args, removed)
        self.invoke_sync(args, removed, state, command, fails=True)
        self.assertEqual(before, self.bytes()); self.assertFalse(self.calls)
        self.inventory(args, records)
        root.mkdir(mode=0o700); incomplete = root / 'pending'; incomplete.mkdir(mode=0o700)
        (incomplete / 'rollout.json').write_text(json.dumps({'format': 2, 'batch_id': 'pending', 'published': False}))
        self.invoke_sync(args, records, state, command, fails=True)
        self.assertEqual(before, self.bytes())

    def test_sync_interrupted_bookkeeping_and_invitation_removal_retry(self):
        args, _, state, root, command = self.rollout_fixture()
        records = self.all_records(); self.inventory(args, records)
        self.invoke_sync(args, records, state, command)
        records['test-device'] = {'id': 'test-device', 'name': 'Тест'}; self.inventory(args, records)
        real_update = e.update
        def interrupted(*arguments):
            real_update(*arguments)
            raise RuntimeError('Interrupted after committed SOPS transaction')
        with patch.object(e, 'update', side_effect=interrupted):
            self.invoke_sync(args, records, state, command, fails=True)
        enrolled = self.bytes()
        self.invoke_sync(args, records, state, command)
        self.assertEqual(enrolled, self.bytes())
        del records['test-device']; self.inventory(args, records)
        self.invoke_sync(args, records, state, command, fails=True,
                         remove=RuntimeError('SECRET_TOOL_DIAGNOSTIC'))
        after = self.bytes()
        self.assertIn('test-device', json.loads((state / 'sync.json').read_text())['devices'])
        _, _, count = self.invoke_sync(args, records, state, command)
        self.assertEqual(count, 1); self.assertEqual(after, self.bytes())
        self.assertNotIn('test-device', json.loads((state / 'sync.json').read_text())['devices'])

    def test_platform_forbidden_and_legacy_delivery_migration_blocks(self):
        args, records, state, root, command = self.rollout_fixture()
        Path(args.target).write_text('devices:\n  - id: test-device\n    name: Test\n    platform: ios\n')
        with self.assertRaises(e.Refusal):
            e.manifest(args.target)
        root.mkdir(mode=0o700); legacy = root / 'legacy'; legacy.mkdir(mode=0o700)
        original = json.dumps({'batch_id': 'old', 'devices': records, 'packages': {'mother-android': 'x'*32}, 'published': True})
        (legacy / 'rollout.json').write_text(original)
        self.invoke_rollout(args, records, state, command, fails=True)
        self.assertEqual((legacy / 'rollout.json').read_text(), original)
        self.assertFalse(self.calls)
        args.migrate_delivery = True
        self.invoke_rollout(args, records, state, command)
        self.assertEqual((legacy / 'rollout.json').read_text(), original)
        self.assertEqual(len(e.known_invitations(root, 'mother-android')), 2)

    def test_sync_failed_revocation_keeps_invitations_and_requires_server_retry(self):
        args, _, state, root, command = self.rollout_fixture()
        records = self.all_records(); self.inventory(args, records)
        self.invoke_sync(args, records, state, command)
        records['test-device'] = {'id': 'test-device', 'name': 'Тест'}; self.inventory(args, records)
        self.invoke_sync(args, records, state, command)
        del records['test-device']; self.inventory(args, records)
        self.fail_at = 'cherry'
        text, _, removals = self.invoke_sync(args, records, state, command, fails=True)
        self.assertEqual(removals, 0)
        self.assertIn('revocation is NOT declared complete', text)
        self.assertEqual(self.rollout_counts(), (5, 1, 1))
        local_after = self.bytes()
        self.fail_at = None
        _, _, removals = self.invoke_sync(args, records, state, command)
        self.assertEqual(removals, 1)
        self.assertEqual(local_after, self.bytes())
        self.assertEqual(self.rollout_counts(), (7, 1, 1))

    def test_sync_legacy_migration_requires_explicit_ack_before_any_mutation(self):
        args, _, state, root, command = self.rollout_fixture()
        records = self.all_records(); self.inventory(args, records)
        self.invoke_sync(args, records, state, command)
        root.mkdir(mode=0o700); legacy = root / 'legacy'; legacy.mkdir(mode=0o700)
        old = json.dumps({'batch_id': 'old', 'devices': {d: dict(v, platform='ios') for d, v in records.items()},
                          'packages': {'mother-android': 'x'*32}, 'published': True})
        (legacy / 'rollout.json').write_text(old)
        records['mother-android']['name'] = 'Мама!'; self.inventory(args, records)
        before = self.bytes()
        self.invoke_sync(args, records, state, command, fails=True)
        self.assertEqual(before, self.bytes()); self.assertFalse((state / 'sync-pending.json').exists())
        self.remote = {s: True for s in e.STORES}
        self.deployed_hashes = {s: e.digest(p.read_bytes()) for s, p in self.paths.items()}
        args.migrate_delivery = True
        self.invoke_sync(args, records, state, command)
        self.assertEqual(before, self.bytes()); self.assertEqual(self.rollout_counts(), (0, 1, 1))
        self.assertEqual((legacy / 'rollout.json').read_text(), old)
        self.assertEqual(len(e.known_invitations(root, 'mother-android')), 2)

    def test_durable_registry_survives_completed_receipt_cleanup(self):
        args, _, state, root, command = self.rollout_fixture()
        records = self.all_records(); self.inventory(args, records)
        self.invoke_sync(args, records, state, command)
        records['test-device'] = {'id': 'test-device', 'name': 'Тест'}; self.inventory(args, records)
        self.invoke_sync(args, records, state, command)
        before = self.registry(); credentials = self.bytes()
        e.shutil.rmtree(root); e.shutil.rmtree(state)
        calls = len(self.calls)
        self.invoke_sync(args, records, state, command)
        self.assertTrue(before == self.registry() and credentials == self.bytes())
        self.assertEqual(calls, len(self.calls))
        # A removed device uses SOPS history, even with all local receipts gone.
        del records['test-device']; self.inventory(args, records)
        _, _, removals = self.invoke_sync(args, records, state, command)
        self.assertEqual(removals, 1)
        record = self.registry()['devices']['test-device']
        self.assertTrue(record['state'] == 'revoked' and record['preferred'] is None)
        self.assertTrue(all(i['status'] == 'revoked' for i in record['invitations']))
        with self.assertRaises(e.Refusal):
            e.preferred_invitation(self.registry(), 'test-device')
        with self.assertRaises(e.Refusal):
            e.issue_invitation(self.registry(), 'test-device')

    def test_lost_pending_journal_fails_closed_without_rotation(self):
        args, _, state, root, command = self.rollout_fixture()
        records = self.all_records(); self.inventory(args, records)
        self.invoke_sync(args, records, state, command)
        records['test-device'] = {'id': 'test-device', 'name': 'Тест'}; self.inventory(args, records)
        self.fail_at = 'cherry'
        self.invoke_sync(args, records, state, command, fails=True)
        before = self.registry(); credentials = self.bytes(); calls = len(self.calls)
        e.shutil.rmtree(root); e.shutil.rmtree(state)
        text, _, _ = self.invoke_sync(args, records, state, command, fails=True)
        self.assertIn('Fail closed', text)
        self.assertTrue(before == self.registry() and credentials == self.bytes())
        self.assertEqual(calls, len(self.calls))
        self.cli('add', 'another-device', '--apply', '--trusted-family', ok=False)
        self.assertTrue(before == self.registry() and credentials == self.bytes())

    def test_invitation_migration_multiple_and_missing_keys(self):
        root = self.directory / '.private/deliveries/retained'; root.mkdir(parents=True)
        registry = self.registry(); device = 'mother-android'
        first = copy.deepcopy(e.preferred_invitation(registry, device))
        e.issue_invitation(registry, device)
        second = e.preferred_invitation(registry, device)
        for n, item in enumerate((first, second)):
            package = root / str(n); package.mkdir()
            (package / device).mkdir()
            url = f'https://connect.kudyablik.eu/#i={item["id"]}&k={item["key"]}'
            (package / device / 'invitation.txt').write_text(url + '\n')
            (package / 'rollout.json').write_text(json.dumps({'published': True, 'packages': {device: item['id']}}))
            model = {'device': device, 'demo': False}
            nonce = os.urandom(12); ciphertext = b'KPA1' + nonce + e.AESGCM(e.fragment_key(item['key'])).encrypt(
                nonce, json.dumps(model).encode(), b'KPA1:' + item['id'].encode())
            (package / (item['id'] + '.bin')).write_bytes(ciphertext)
        missing = 'm' * 32
        orphan = {'id': 'o'*32, 'key': base64.urlsafe_b64encode(os.urandom(32)).decode().rstrip('='), 'status': 'unassigned'}
        orphan_path = root / 'orphan'; orphan_path.mkdir()
        (orphan_path/'invitation.txt').write_text(f'https://connect.kudyablik.eu/#i={orphan["id"]}&k={orphan["key"]}\n')
        other = root / 'missing'; other.mkdir()
        (other / 'rollout.json').write_text(json.dumps({'published': True, 'packages': {'father-android': missing}}))
        snapshot = {p: p.read_bytes() for p in root.rglob('*') if p.is_file()}
        found, _, _ = e.scan_invitations([root], self.all_records())
        self.assertTrue(found[first['id']]['key'] == first['key'] and found[second['id']]['key'] == second['key'])
        self.assertTrue(found[missing]['key'] is None)
        registry['devices'] = {}; registry['inventory'] = None; self.save_registry(registry)
        args = SimpleNamespace(output_root=str(root), apply=False, prefer=[])
        output = io.StringIO()
        with patch.object(e, 'REPO', self.directory), contextlib.redirect_stdout(output):
            e.migrate_invitations(args, self.all_records(), self.paths, self.state)
        self.assertIn('UNKNOWN', output.getvalue())
        self.assertTrue(first['key'] not in output.getvalue() and second['key'] not in output.getvalue())
        args.apply = True; args.prefer = [device + '=' + first['id']]
        with patch.object(e, 'REPO', self.directory), patch('builtins.input', return_value='apply'), contextlib.redirect_stdout(io.StringIO()):
            e.migrate_invitations(args, self.all_records(), self.paths, self.state)
        migrated = self.registry()
        self.assertTrue(migrated['unassigned'] == [orphan])
        with self.assertRaises(e.Refusal):
            e.preferred_invitation(migrated, orphan['id'])
        with patch.object(e, 'scan_invitations', return_value=({orphan['id']:{'device':device, 'key':orphan['key'], 'publication':'unknown'}},0,0)), \
             patch.object(e, 'REPO', self.directory), self.assertRaises(e.Refusal):
            e.migrate_invitations(args, self.all_records(), self.paths, self.state)
        self.assertTrue(len(migrated['devices'][device]['invitations']) == 2)
        self.assertTrue(e.preferred_invitation(migrated, device)['key'] == first['key'])
        with self.assertRaises(e.Refusal):
            e.preferred_invitation(migrated, 'father-android')
        self.assertTrue(all(p.read_bytes() == b for p, b in snapshot.items()))
        # Wrong key / authenticated payload mismatch fails closed.
        broken = root / '0' / device / 'invitation.txt'
        broken.write_text(broken.read_text().replace(first['key'], second['key']))
        with self.assertRaises(Exception):
            e.scan_invitations([root], self.all_records())

    def test_four_file_registry_transaction_failure_restores_every_file(self):
        documents = dict(self.documents(), invitations=self.registry())
        proposed = e.plan(documents, e.validate(documents), ['test-device'])
        e.issue_invitation(proposed['invitations'], 'test-device')
        paths = dict(self.paths, invitations=self.registry_path)
        before = {s: p.read_bytes() for s, p in paths.items()}
        replace = os.replace
        def fail_registry(src, dst):
            if Path(dst) == self.registry_path and Path(src).name.endswith('enroll-new'):
                raise OSError('simulated registry replacement failure')
            return replace(src, dst)
        with patch.object(e.os, 'replace', side_effect=fail_registry), self.assertRaises(OSError):
            e.update(paths, documents, proposed, self.state, before)
        self.assertTrue(all(p.read_bytes() == before[s] for s, p in paths.items()))
        self.assertFalse((self.state / 'pending').exists())

    def test_registry_final_commit_survives_local_bookkeeping_failure(self):
        args, _, state, root, command = self.rollout_fixture()
        records = self.all_records(); self.inventory(args, records)
        self.invoke_sync(args, records, state, command)
        records['test-device'] = {'id': 'test-device', 'name': 'Тест'}; self.inventory(args, records)
        real_update = e.update_invitations
        def fail_after_commit(paths, registry, state, expected, expected_hashes=None):
            real_update(paths, registry, state, expected, expected_hashes)
            raise RuntimeError('Interrupted after durable completion')
        with patch.object(e, 'update_invitations', side_effect=fail_after_commit):
            self.invoke_sync(args, records, state, command, fails=True)
        self.assertIsNone(self.registry()['pending'])
        self.assertTrue((state / 'sync-pending.json').exists())
        calls = len(self.calls); before = self.registry()
        self.invoke_sync(args, records, state, command)
        self.assertEqual(calls, len(self.calls))
        self.assertFalse((state / 'sync-pending.json').exists())
        self.assertTrue(self.registry() == before)

    def test_explicit_reissue_required_and_revoked_device_refused(self):
        registry = self.registry(); registry['inventory'] = self.all_records()
        device = 'mother-android'; registry['devices'][device]['preferred'] = None
        for item in registry['devices'][device]['invitations']:
            item['key'] = None
        self.save_registry(registry)
        before = self.registry_path.read_bytes()
        manifest = self.directory / 'devices.yml'
        manifest.write_text(e.yaml.safe_dump({'devices': list(self.all_records().values())}))
        self.cli('invitations-reissue', device, '--manifest', str(manifest))
        self.assertTrue(self.registry_path.read_bytes() == before)

        self.cli('invitations-reissue', device, '--manifest', str(manifest), '--apply', ok=False)
        self.assertTrue(self.registry_path.read_bytes() == before)
        result = subprocess.run([str(e.REPO / 'apps/clients/enroll.sh'), 'invitations-reissue', device,
            '--manifest', str(manifest), '--secrets-dir', str(self.secrets), '--state-dir', str(self.state), '--apply'],
            input=f'REISSUE {device}\n'.encode(), capture_output=True)
        self.assertEqual(result.returncode, 0, 'Explicit dummy reissue failed; values suppressed')
        registry = self.registry(); item = e.preferred_invitation(registry, device)
        self.assertTrue(len(registry['devices'][device]['invitations']) == 2 and item['publication'] == 'unpublished')
        self.assertTrue(item['key'].encode() not in result.stdout + result.stderr)
        registry['devices'][device]['state'] = 'revoked'; registry['devices'][device]['preferred'] = None
        for item in registry['devices'][device]['invitations']:
            item['status'] = 'revoked'
        self.save_registry(registry); before = self.registry_path.read_bytes()
        result = subprocess.run([str(e.REPO / 'apps/clients/enroll.sh'), 'invitations-reissue', device,
            '--manifest', str(manifest), '--secrets-dir', str(self.secrets), '--state-dir', str(self.state), '--apply'],
            input=f'REISSUE {device}\n'.encode(), capture_output=True)
        self.assertNotEqual(result.returncode, 0)
        self.assertTrue(self.registry_path.read_bytes() == before)

    def test_regenerated_ciphertext_uses_registered_id_and_fresh_nonce(self):
        device = 'mother-android'; item = e.preferred_invitation(self.registry(), device)
        before = self.registry_path.read_bytes(); ciphertexts = []
        for number in range(2):
            output = self.directory / f'repair-candidate-{number}'
            result = subprocess.run([str(e.REPO / '.venv/bin/python'), str(e.REPO / 'apps/clients/generate.py'),
                device, str(output), '--existing', '--secrets-dir', str(self.secrets)], capture_output=True)
            self.assertTrue(result.returncode == 0, 'Dummy repair generation failed; values suppressed')
            self.assertTrue(item['key'].encode() not in result.stdout + result.stderr)
            ciphertext = (output / 'public/invitations' / (item['id'] + '.bin')).read_bytes()
            model = json.loads(e.AESGCM(e.fragment_key(item['key'])).decrypt(
                ciphertext[4:16], ciphertext[16:], b'KPA1:' + item['id'].encode()))
            self.assertTrue(model['device'] == device)
            ciphertexts.append(ciphertext)
        self.assertTrue(ciphertexts[0][4:16] != ciphertexts[1][4:16])
        self.assertTrue(self.registry_path.read_bytes() == before)

    def test_native_publication_guard_accepts_missing_or_identical_only(self):
        play = e.yaml.safe_load((e.REPO / 'playbooks/clients-site.yml').read_text())[0]
        names = ('Inspect the controller\'s public-only source',
                 'Inspect only the exact invitation destinations before publication',
                 'Refuse replacing a different existing invitation ciphertext')
        tasks = [next(t for t in play['pre_tasks'] if t['name'] == name) for name in names]
        source, target = self.directory / 'public', self.directory / 'static'
        (source / 'invitations').mkdir(parents=True); (target / 'invitations').mkdir(parents=True)
        invitation = 'x' * 32 + '.bin'
        candidate = source / 'invitations' / invitation; candidate.write_bytes(b'KPA1' + os.urandom(80))
        destination = target / 'invitations' / invitation
        test_play = self.directory / 'publication-check.yml'
        test_play.write_text(e.yaml.safe_dump([{'name': 'Local dummy publication checks', 'hosts': 'localhost',
            'connection': 'local', 'gather_facts': False, 'become': False,
            'vars': {'clients_public_dir': str(source), 'clients_site_dir': str(target)}, 'tasks': tasks}]))
        def check(success):
            result = subprocess.run(['ansible-playbook', '-i', 'localhost,', str(test_play)], capture_output=True)
            self.assertTrue((result.returncode == 0) == success, 'Dummy native publication guard mismatch; logs suppressed')
        check(True)  # New ID, missing destination.
        destination.write_bytes(candidate.read_bytes()); check(True)  # Exact retry.
        destination.write_bytes(b'KPA1' + os.urandom(80)); check(False)
        destination.unlink(); destination.symlink_to(candidate); check(False)

    def test_pending_publication_verified_and_recoverable_without_local_output(self):
        _, _, state, _, _ = self.rollout_fixture(); state.mkdir(mode=0o700)
        records = self.all_records(); manifest = self.directory / 'devices.yml'
        manifest.write_text(e.yaml.safe_dump({'devices': list(records.values())}))
        registry = self.registry(); registry['inventory'] = records; device = 'mother-android'
        for d in records:
            if d != device:
                e.preferred_invitation(registry, d)['publication'] = 'published'
        registry['unassigned'] = [{'id':'o'*32, 'key':base64.urlsafe_b64encode(os.urandom(32)).decode().rstrip('='), 'status':'unassigned'}]
        self.save_registry(registry)
        original_item = copy.deepcopy(e.preferred_invitation(registry, device)); credentials = self.bytes()
        args = SimpleNamespace(output_root=str(self.directory/'.private/deliveries'), manifest=str(manifest),
                               publication_dir=None, apply=False)
        real_run = e.run; generations = []; uploads = []; served = {}; assets = {}; fail_verify = [False]
        def command(argv, data=None):
            if len(argv)<2 or not argv[1].endswith('/generate.py'):
                return real_run(argv, data)
            d, package = argv[2], Path(argv[3]); generations.append(d)
            package.mkdir(); (package/'public/invitations').mkdir(parents=True)
            item = e.preferred_invitation(self.registry(), d); documents = self.documents(); index = e.validate(documents)
            connections = []
            for store in ('netcup','cherry'):
                config = {'outbounds':[{'settings':{'vnext':[{'users':[{'id':index[store][d]['id']}]}]}}]}
                connections.append({'files':[{'content':json.dumps(config)}]})
            peer = index['amneziawg'][d]
            connections.append({'files':[{'content':f'[Interface]\nPrivateKey = {peer["private_key"]}\nAddress = {peer["address"]}/32\n[Peer]\nPresharedKey = {peer["preshared_key"]}\n'}]})
            nonce = os.urandom(12); model = json.dumps({'device':d,'demo':False,'connections':connections}).encode()
            ciphertext = b'KPA1'+nonce+e.AESGCM(e.fragment_key(item['key'])).encrypt(nonce, model, b'KPA1:'+item['id'].encode())
            (package/'public/invitations'/(item['id']+'.bin')).write_bytes(ciphertext)
            for name in ('index.html','portal.css','portal.js'):
                (package/'public'/name).write_bytes((self.directory/'apps/clients'/name).read_bytes())
            (package/'package.json').write_text(json.dumps({'format':2,'device':d,'invitation_id':item['id'],'batch_id':None,
                'files':{str(p.relative_to(package)):e.digest(p.read_bytes()) for p in package.rglob('*') if p.is_file()}}))
            return b''
        def upload(argv, **kwargs):
            uploads.append(argv)
            self.assertIn('clients_site_publication_only=true', argv)
            self.assertTrue(str(self.directory/'playbooks/clients-site.yml') in argv)
            source = Path(next(json.loads(a)['clients_public_dir'] for a in argv if a.startswith('{')))
            served.update({p.stem:p.read_bytes() for p in (source/'invitations').glob('*.bin')})
            assets.update({n:(source/n).read_bytes() for n in ('index.html','portal.css','portal.js')})
            return True
        def public(invitation):
            if served and fail_verify[0]:
                fail_verify[0] = False
                return None
            return served.get(invitation)
        with patch.object(e, 'REPO', self.directory), patch.object(e, 'run', side_effect=command), \
             patch.object(e, 'rollout_command', side_effect=upload), patch.object(e, 'public_ciphertext', side_effect=public), \
             patch.object(e, 'public_file', side_effect=lambda name:assets.get(name)), patch('builtins.input',return_value='publish'), \
             contextlib.redirect_stdout(io.StringIO()):
            before = self.registry_path.read_bytes()
            batch = e.publish_pending(args, records, self.paths, state)
            receipt = json.loads((batch/'publication.json').read_text())
            self.assertTrue(receipt['devices']=={device:original_item['id']})
            self.assertTrue(not uploads and self.registry_path.read_bytes()==before)
            self.assertTrue(original_item['key'] not in (batch/'publication.json').read_text())
            args.publication_dir = str(batch); args.apply = True
            served[original_item['id']] = b'KPA1'+os.urandom(50)
            with self.assertRaises(e.Refusal):
                e.publish_pending(args, records, self.paths, state)
            self.assertTrue(self.registry_path.read_bytes()==before and not uploads)
            served.clear(); fail_verify[0] = True
            with self.assertRaises(e.Refusal):
                e.publish_pending(args, records, self.paths, state)
            current = e.preferred_invitation(self.registry(), device)
            self.assertTrue(current['publication']=='unpublished' and current.get('ciphertext_sha256'))
            self.assertTrue((current['id'],current['key'])==(original_item['id'],original_item['key']))
            e.shutil.rmtree(batch); e.shutil.rmtree(state); state.mkdir(mode=0o700)
            args.apply = False; args.publication_dir = None
            recovered = e.publish_pending(args, records, self.paths, state)
            self.assertEqual(len(generations),1)  # Reuse authenticated public bytes after losing all local output.
            args.apply = True; args.publication_dir = str(recovered)
            e.publish_pending(args, records, self.paths, state)
            current = e.preferred_invitation(self.registry(), device)
            self.assertTrue(current['publication']=='published')
            self.assertTrue(e.digest(served[current['id']])==current['ciphertext_sha256'])
            self.assertTrue(self.bytes()==credentials and len(uploads)==2)
            args.apply = False; args.publication_dir = None
            self.assertIsNone(e.publish_pending(args, records, self.paths, state))

    def test_native_publication_only_skips_all_configuration(self):
        play = e.yaml.safe_load((e.REPO/'playbooks/clients-site.yml').read_text())[0]
        play['hosts'] = 'localhost'; play['connection'] = 'local'; play['become'] = False
        source, target = self.directory/'source', self.directory/'static'
        (source/'invitations').mkdir(parents=True); (target/'invitations').mkdir(parents=True)
        assets = self.directory/'apps/clients'; assets.mkdir(parents=True)
        for name in ('index.html','portal.css','portal.js'):
            data = (e.REPO/'apps/clients'/name).read_bytes()
            (source/name).write_bytes(data); (assets/name).write_bytes(data)
        ciphertext = source/'invitations'/('x'*32+'.bin'); ciphertext.write_bytes(b'KPA1'+os.urandom(80))
        sentinel = self.directory/'configuration-must-not-exist'
        play['vars'].update(clients_site_dir=str(target), clients_caddy_dir=str(sentinel),
            clients_public_dir=str(source),clients_site_publication_only=True,
            clients_site_preparation_approved=True,warpgate_public_enabled=True)
        play['tasks'][-1]['ansible.builtin.copy'].update(owner=str(os.getuid()),group=str(os.getgid()))
        (self.directory/'playbooks/tasks').mkdir(parents=True)
        e.shutil.copyfile(e.REPO/'playbooks/tasks/clients-site-config.yml',self.directory/'playbooks/tasks/clients-site-config.yml')
        test_play=self.directory/'playbooks/clients-site.yml'; test_play.write_text(e.yaml.safe_dump([play]))
        result=subprocess.run(['ansible-playbook','-i','localhost,',str(test_play)],capture_output=True)
        self.assertTrue(result.returncode==0,'Local native publication-only test failed; diagnostics suppressed')
        self.assertFalse(sentinel.exists())
        self.assertTrue((target/'invitations'/ciphertext.name).read_bytes()==ciphertext.read_bytes())
        self.assertTrue(all((target/n).read_bytes()==(source/n).read_bytes() for n in ('index.html','portal.css','portal.js')))

    def test_generate_all_clean_mac_exact_urls_and_demo_without_sops(self):
        repo = self.directory / 'clean-mac'; repo.mkdir()
        for directory in ('apps/clients', 'apps/amneziawg', 'playbooks/templates', 'inventory'):
            e.shutil.copytree(e.REPO / directory, repo / directory, ignore=e.shutil.ignore_patterns('__pycache__'))
        e.shutil.copyfile(e.REPO / 'playbooks/clients.yml', repo / 'playbooks/clients.yml')
        (repo / '.venv').symlink_to(e.REPO / '.venv', target_is_directory=True)
        secrets_dir = repo / 'secrets'; secrets_dir.mkdir()
        device = 'mother-android'; records = {device: self.all_records()[device]}
        documents = self.documents()
        for store, field in e.STORES.items():
            documents[store][field] = [p for p in documents[store][field] if e.canonical(p['name' if store == 'amneziawg' else 'email']) == device]
            (secrets_dir / f'{store}.sops.yml').write_bytes(self.encrypt(documents[store]))
        registry = self.registry(); registry['inventory'] = records
        registry['devices'] = {device: registry['devices'][device]}
        (secrets_dir / 'invitations.sops.yml').write_bytes(self.encrypt(registry))
        (repo / 'devices.yml').write_text(e.yaml.safe_dump({'devices': list(records.values())}))
        expected = copy.deepcopy(e.preferred_invitation(registry, device))
        expected_url = f'https://connect.kudyablik.eu/#i={expected["id"]}&k={expected["key"]}'
        state = self.directory / 'clean-state'
        argv = [str(repo / 'apps/clients/enroll.sh'), 'generate-all', '--state-dir', str(state)]
        snapshots = {p: p.read_bytes() for p in secrets_dir.iterdir()}
        def generate(demo=False):
            result = subprocess.run(argv + (['--demo', '--secrets-dir', str(repo / 'NONEXISTENT')] if demo else []), capture_output=True)
            self.assertTrue(result.returncode == 0, 'Clean-Mac generation failed; sensitive output suppressed')
            self.assertTrue(expected['key'].encode() not in result.stdout + result.stderr)
            delivery = next((repo / '.private/deliveries').glob('*/' + device))
            self.assertFalse((delivery / 'public').exists())
            self.assertTrue(all(p.stat().st_mode & 0o777 == (0o700 if p.is_dir() else 0o600)
                                for p in (repo / '.private').rglob('*')))
            return delivery
        first = generate()
        self.assertTrue((first / 'invitation.txt').read_text().strip() == expected_url)
        # Delete every output and completed/local receipt: no reconstruction input is there.
        e.shutil.rmtree(repo / '.private'); e.shutil.rmtree(state)
        second = generate()
        self.assertTrue((second / 'invitation.txt').read_text().strip() == expected_url)
        check = '''import sys,pikepdf,pathlib
p=pathlib.Path(sys.argv[1]); u=(p/'invitation.txt').read_text().strip()
for variant in ('ios','android'):
 with pikepdf.open(p/f'guide-{variant}.pdf',password='dima') as pdf:
  assert u in [str(a.get('/A',{}).get('/URI','')) for a in pdf.pages[0].get('/Annots',[])]
'''
        result = subprocess.run([str(e.REPO / '.venv/bin/python'), '-c', check, str(second)], capture_output=True)
        self.assertTrue(result.returncode == 0, 'Reconstructed PDF URL mismatch; values suppressed')
        self.assertTrue(all(p.read_bytes() == b for p, b in snapshots.items()))
        # Missing keys must never turn into implicit reissue.
        registry['devices'][device]['invitations'][0]['key'] = None
        registry['devices'][device]['preferred'] = None
        (secrets_dir / 'invitations.sops.yml').write_bytes(self.encrypt(registry))
        failed = subprocess.run(argv, capture_output=True)
        self.assertNotEqual(failed.returncode, 0)
        self.assertEqual(len(list((repo / '.private/deliveries').iterdir())), 1)
        e.shutil.rmtree(repo / '.private')
        # No SOPS files at all are needed for --demo.
        e.shutil.rmtree(secrets_dir)
        generate(demo=True)

    def test_portal_platform_detection_and_manual_switch_unchanged(self):
        source = (e.REPO / 'apps/clients/portal.js').read_text()
        detection = e.re.search(r'function detectedPlatform\(\) \{.*?\n  \}', source, e.re.S).group(0)
        script = '''const fs=require('fs'); const source=fs.readFileSync(0,'utf8');
const detect=new Function('navigator',source+';return detectedPlatform();');
for (const [ua,touch,expected] of [['iPhone',0,'ios'],['iPad',0,'ios'],['Macintosh',5,'ios'],['Android',0,'android'],['Windows',0,'windows'],['Macintosh',0,'macos']]) {
 if(detect({userAgent:ua,maxTouchPoints:touch})!==expected) process.exit(1);
}'''
        e.run(['node', '-e', script], detection.encode())
        self.assertIn("$('platform').addEventListener('change', render)", source)
        self.assertEqual(set(e.describe('suffix-iphone', {})), {'id', 'name', 'label'})

    def test_portal_happ_buttons_copy_both_routes_without_navigation(self):
        source = (e.REPO / 'apps/clients/portal.js').read_text()
        # Exercise the actual card actions and clipboard helper, without an app
        # dispatcher or browser dependency. Full dummy browser QA is separate.
        script = r'''
const assert=require('node:assert/strict'), source=require('fs').readFileSync(0,'utf8');
const helper=source.slice(source.indexOf('  async function copy('),source.indexOf('  function closeCopy('));
const start=source.indexOf('        card.append(action(`Скопировать для ${app}`');
const actions=source.slice(start,source.indexOf('\n      card.append(result);',start)).replace(/\n      }$/, '');
const run=new Function('navigator','guide','connection', `
  const bundle={}; let fallback;
  const result={textContent:''}, card={children:[],append(...items){this.children.push(...items)}};
  const node=(tag,css,textContent)=>({tag,textContent,addEventListener(){}});
  const action=(textContent,css,click)=>({tag:'button',textContent,click});
  const showText=value=>{fallback=value};
  const app=guide.client==='happ'?'Happ':'Shadowrocket', imported=connection.imports[guide.client];
  ${helper}\n${actions}
  return {card,result,getFallback:()=>fallback};
`);
(async()=>{
 for(const route of ['Frodo','Bilbo']) for(const client of ['shadowrocket','happ']) {
  const connection={imports:{happ:{uri:'vless://dummy-happ-'+route},shadowrocket:{uri:'vless://dummy-shadowrocket-'+route}}};
  let copied,blocked=false;
  const navigator={clipboard:{writeText:async value=>{if(blocked)throw Error('blocked');copied=value}}};
  const {card,result,getFallback}=run(navigator,{client},connection);
  const happ=card.children.find(x=>x.tag==='button'&&x.textContent==='Скопировать для Happ');
  assert(happ); await happ.click();
  assert.equal(copied,connection.imports.happ.uri);
  assert(result.textContent.includes('Скопировано ✓ Открой Happ → «+» → импорт из буфера'));
  const links=card.children.filter(x=>x.tag==='a');
  assert.equal(links.length,client==='shadowrocket'?1:0);
  for(const link of links){assert(link.textContent.includes('Shadowrocket'));assert.equal(link.href,connection.imports.shadowrocket.uri)}
  blocked=true; await happ.click();
  assert.equal(getFallback(),connection.imports.happ.uri);
  assert(result.textContent.includes('Затем открой Happ → «+» → импорт из буфера'));
 }
})().catch(()=>process.exitCode=1);
'''
        e.run(['node', '-e', script], source.encode())

    def test_invalid_pdf_invitation_origin_refused_and_removal_requires_404(self):
        for origin in ('http://example.invalid', 'https://example.invalid/#k=do-not-log', 'https://user:password@example.invalid'):
            destination = self.directory / ('invalid-' + uuid.uuid4().hex)
            result = subprocess.run([str(e.REPO / '.venv/bin/python'), str(e.REPO / 'apps/clients/generate.py'),
                'dummy-device', str(destination), '--demo', '--origin', origin], capture_output=True)
            self.assertNotEqual(result.returncode, 0); self.assertFalse(destination.exists())
            self.assertNotIn(b'do-not-log', result.stderr); self.assertNotIn(b'password@example', result.stderr)
        from urllib.error import HTTPError, URLError
        for code in (404, 403):
            error = HTTPError('https://unavailable.invalid', code, 'offline', {}, None)
            with patch.object(e, 'rollout_command'), patch('urllib.request.urlopen', side_effect=error):
                if code == 404:
                    e.remove_invitation('x'*32)
                else:
                    with self.assertRaises(e.Refusal):
                        e.remove_invitation('x'*32)
        with patch.object(e, 'rollout_command'), patch('urllib.request.urlopen', side_effect=URLError('unavailable')):
            with self.assertRaises(e.Refusal):
                e.remove_invitation('x'*32)

    def test_awg_runtime_peer_verification_ignores_file_mtime(self):
        # Execute the actual read-only tasks with dummy data and local Ansible.
        tasks = e.yaml.safe_load((e.REPO / 'playbooks/clients-rollout.yml').read_text())[0]['tasks']
        timestamp = copy.deepcopy(next(t for t in tasks if 'ansible.builtin.shell' in t))
        peers = next(t for t in tasks if t['name'] == 'Require the exact enrolled AWG peer set')
        config = self.directory / 'awg0.conf'; config.write_text('# dummy config\n')
        os.utime(config, (1800000000, 1800000000))
        keys = [p['public_key'] for p in self.original['amneziawg']['amneziawg_clients']]
        variables = {'rollout_store': 'amneziawg', 'rollout_dir': str(self.directory),
                     'rollout_config': config.name, 'vpn_state': {'stdout': json.dumps({'StartedAt': '2026-01-01T00:00:00Z'})},
                     'amneziawg_clients': [{'public_key': key} for key in keys],
                     'running_peers': {'stdout_lines': list(reversed(keys))}}
        playbook = self.directory / 'verify.yml'
        def check(expected):
            playbook.write_text(e.yaml.safe_dump([{'hosts': 'localhost', 'connection': 'local',
                'gather_facts': False, 'vars': variables, 'tasks': [timestamp, peers]}]))
            result = subprocess.run(['ansible-playbook', '-i', 'localhost,', str(playbook)], capture_output=True)
            self.assertEqual(result.returncode == 0, expected, 'Dummy runtime verification outcome differs; output suppressed')
            self.assertTrue(all(key.encode() not in result.stdout + result.stderr for key in keys))
        check(True)  # Later mtime, same public keys: AWG must pass.
        variables['running_peers']['stdout_lines'] = keys[:-1]
        check(False)  # Missing peer must fail, despite the timestamp being skipped.
        variables['running_peers']['stdout_lines'] = keys + [peer('extra', '10.203.60.99')['public_key']]
        check(False)  # An extra running peer must fail too.
        # GNU tools are used by production Linux; reuse their installed Homebrew
        # names on macOS without changing the production command or adding tools.
        if e.sys.platform != 'darwin' or (e.shutil.which('gdate') and e.shutil.which('gstat')):
            if e.sys.platform == 'darwin':
                timestamp['ansible.builtin.shell']['cmd'] = timestamp['ansible.builtin.shell']['cmd'].replace(
                    'date -d', e.shutil.which('gdate') + ' -d').replace('stat -c', e.shutil.which('gstat') + ' -c')
            variables['rollout_store'] = 'netcup'
            check(False)  # Xray still rejects a container predating the config.
            variables['vpn_state']['stdout'] = json.dumps({'StartedAt': '2030-01-01T00:00:00Z'})
            check(True)

    def test_private_delivery_default_and_repository_boundary(self):
        manifest = self.directory / 'devices.yml'
        manifest.write_text('devices:\n  - id: mother-android\n    name: Мама\n')
        text = self.cli('rollout', str(manifest))
        self.assertIn(str(e.REPO / '.private/deliveries'), text)
        repo = self.directory / 'repo'; repo.mkdir(mode=0o700)
        root = repo / '.private/deliveries'
        with patch.object(e, 'REPO', repo):
            self.assertEqual(e.protected_directory(str(root)), root)
            root.mkdir(parents=True, mode=0o700)
            self.assertEqual(e.protected_directory(str(root / 'batch')), root / 'batch')
            for path in (repo, repo / '.private', repo / '.private/other', repo / 'deliveries',
                         repo / '.private/deliveries-other', root / '../escape'):
                with self.assertRaises(e.Refusal):
                    e.protected_directory(str(path))
            (root / 'link').symlink_to(self.home, target_is_directory=True)
            with self.assertRaises(e.Refusal):
                e.protected_directory(str(root / 'link/batch'))
            root.chmod(0o755)
            with self.assertRaises(e.Refusal):
                e.protected_directory(str(root / 'batch'))
            root.chmod(0o700)
            (repo / '.private').chmod(0o755)
            with self.assertRaises(e.Refusal):
                e.protected_directory(str(root))
            (repo / '.private').chmod(0o700)
            repo.chmod(0o777)
            with self.assertRaises(e.Refusal):
                e.protected_directory(str(root))
            repo.chmod(0o700)
        script = '''import sys,pathlib
sys.path.insert(0,sys.argv[1]); import generate as g
g.REPO=pathlib.Path(sys.argv[2]); root=g.REPO/'.private/deliveries'
assert g.protected_output(str(root/'new-package'))==root/'new-package'
for target in (g.REPO/'.private/other',g.REPO/'other',g.REPO/'.private/deliveries-other',root/'link/package',root/'../escape'):
 try: g.protected_output(str(target))
 except ValueError: pass
 else: raise AssertionError('Unsafe repository path accepted')
'''
        e.run([str(e.REPO / '.venv/bin/python'), '-B', '-c', script, str(e.REPO / 'apps/clients'), str(repo)])
        # Exercise the real exporter + PDF generator under the actual allowed
        # repository subtree, using fresh dummy profiles only. Clean up exactly
        # the directories this test creates, preserving any owner deliveries.
        actual_root = e.REPO / '.private/deliveries'
        created = [p for p in (actual_root.parent, actual_root) if not p.exists()]
        actual_root.mkdir(parents=True, exist_ok=True, mode=0o700)
        output = actual_root / ('dummy-test-' + uuid.uuid4().hex)
        try:
            result = subprocess.run([str(e.REPO / '.venv/bin/python'), str(e.REPO / 'apps/clients/generate.py'),
                'dummy-device', str(output), '--demo'], capture_output=True)
            self.assertEqual(result.returncode, 0, 'Private-root dummy packaging failed; output suppressed')
            self.assertTrue(all(p.stat().st_mode & 0o777 == (0o700 if p.is_dir() else 0o600)
                                for p in [output, *output.rglob('*')]))
            ignored = e.run(['git', 'check-ignore', str(output / 'delivery/invitation/invitation.txt')])
            self.assertTrue(ignored)
        finally:
            if output.exists():
                e.shutil.rmtree(output)
            for p in reversed(created):
                p.rmdir()


if __name__ == '__main__':
    unittest.main()
