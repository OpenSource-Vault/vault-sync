import hashlib
import json
import pathlib
import sys
import tempfile
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'scripts'))
from remote_archive import publish, restore, target_name, flat_name
from lfs_inventory import parse_inventory, verify_objects


class RemoteArchiveTests(unittest.TestCase):
    def setUp(self):
        t = tempfile.TemporaryDirectory()
        self.addCleanup(t.cleanup)
        self.root = pathlib.Path(t.name)
        self.snapshot = self.root / 'snapshot'
        path = self.snapshot / 'assets/1/2'
        path.parent.mkdir(parents=True)
        path.write_bytes(b'asset')
        self.sha = hashlib.sha256(b'asset').hexdigest()
        self.manifest = {'version': 1, 'source': 'example/project', 'releases': [{'id': 1}],
                         'files': [{'path': 'assets/1/2', 'name': '../unsafe.zip', 'size': 5, 'sha256': self.sha}]}
        (self.snapshot/'manifest.json').write_text(json.dumps(self.manifest))
        self.target = target_name('example/project')
        self.tag = 'repovault-archive-123-1'
        self.base = 'repos/OpenSource-Vault/' + self.target
        self.uploaded = []
        self.patches = 0
        self.conflict = False
        self.bad_digest = False

    def call(self, endpoint, method='GET', payload=None, file=None):
        if endpoint == self.base:
            return {'full_name': 'OpenSource-Vault/'+self.target, 'private': not self.conflict, 'fork': False,
                    'archived': False, 'disabled': False, 'description': 'RepoVault source: example/project', 'default_branch': 'main'}
        if endpoint.endswith('/actions/permissions'):
            return {'enabled': False}
        if '/commits/' in endpoint:
            return {'sha': 'a'*40}
        if '/matching-refs/' in endpoint:
            return []
        if endpoint == self.base+'/releases' and method == 'POST':
            self.assertTrue(payload['draft'])
            return {'id': 123, 'draft': True, 'tag_name': self.tag}
        if endpoint.startswith('https://uploads.github.com/'):
            data = file.read_bytes()
            item = {'name': endpoint.split('name=')[1], 'size': len(data), 'state': 'uploaded',
                    'digest': 'sha256:' + ('0'*64 if self.bad_digest else hashlib.sha256(data).hexdigest())}
            self.uploaded.append(item)
            return item
        if '/assets?per_page=' in endpoint:
            return self.uploaded
        if method == 'PATCH':
            self.patches += 1
            return {'id': 123, 'draft': False, 'tag_name': self.tag}
        raise AssertionError(endpoint)

    def test_publish_and_remote_integrity(self):
        out = publish('example/project', self.target, self.snapshot, self.tag, self.call)
        self.assertEqual(out['state'], 'published')
        self.assertEqual(out['files'], 1)
        self.assertEqual(self.patches, 1)
        self.assertEqual({a['name'] for a in self.uploaded}, {'manifest.json', 'asset-1-2.bin'})

    def test_wrong_identity_stops(self):
        self.conflict = True
        with self.assertRaises(ValueError):
            publish('example/project', self.target, self.snapshot, self.tag, self.call)
        self.assertEqual(self.uploaded, [])
        self.assertEqual(self.patches, 0)

    def test_digest_failure_never_publishes(self):
        self.bad_digest = True
        with self.assertRaises(ValueError):
            publish('example/project', self.target, self.snapshot, self.tag, self.call)
        self.assertEqual(self.patches, 0)

    def test_restore_and_no_overwrite(self):
        download = self.root/'download'
        download.mkdir()
        (download/'manifest.json').write_text(json.dumps(self.manifest))
        (download/'asset-1-2.bin').write_bytes(b'asset')
        dest = self.root/'restore'
        self.assertEqual(restore(download, dest), 1)
        self.assertEqual((dest/'assets/1/2').read_bytes(), b'asset')
        with self.assertRaises(FileExistsError):
            restore(download, dest)
        (download/'asset-1-2.bin').write_bytes(b'wrong')
        with self.assertRaises(ValueError):
            restore(download, self.root/'bad')

    def test_lfs_missing_corrupt_and_valid(self):
        oid = hashlib.sha256(b'asset').hexdigest()
        self.assertEqual(parse_inventory(oid+' - path\n'+oid+' * other\n'), [oid])
        with self.assertRaises(ValueError):
            parse_inventory('unexpected')
        self.assertEqual(verify_objects([oid], self.root)['missing'], [oid])
        path = self.root/oid[:2]/oid[2:4]/oid
        path.parent.mkdir(parents=True)
        path.write_bytes(b'wrong')
        self.assertEqual(verify_objects([oid], self.root)['corrupt'], [oid])
        path.write_bytes(b'asset')
        self.assertEqual(verify_objects([oid], self.root)['corrupt'], [])

    def test_batch_index_tag_does_not_conflict_with_child_tags(self):
        original = self.call
        def call(endpoint, method='GET', payload=None, file=None):
            if '/matching-refs/' in endpoint:
                return [{'ref':'refs/tags/'+self.tag+'-r1'}]
            return original(endpoint, method, payload, file)
        self.assertEqual(publish('example/project', self.target, self.snapshot, self.tag, call)['state'], 'published')

    def test_exact_existing_tag_still_refuses_overwrite(self):
        original = self.call
        def call(endpoint, method='GET', payload=None, file=None):
            if '/matching-refs/' in endpoint:
                return [{'ref':'refs/tags/'+self.tag}]
            return original(endpoint, method, payload, file)
        with self.assertRaisesRegex(ValueError,'already exists'):
            publish('example/project', self.target, self.snapshot, self.tag, call)
        self.assertEqual(self.uploaded, [])


    def test_opt_in_original_name_preserves_bytes_and_manifest(self):
        item = self.manifest['files'][0]
        item['asset'] = {'id': 2, 'size': 5, 'name': 'Hongguo-1.3.41-75-unsigned.ipa'}
        original = json.dumps(self.manifest)
        (self.snapshot/'manifest.json').write_text(original)
        self.tag += '-r1'
        result = publish('example/project', self.target, self.snapshot, self.tag, self.call, original_names=True)
        self.assertEqual(result['state'], 'published')
        self.assertEqual({x['name'] for x in self.uploaded}, {'manifest.json', item['asset']['name']})
        self.assertEqual((self.snapshot/'manifest.json').read_text(), original)

    def test_named_restore_and_unsafe_fallback(self):
        from remote_archive import with_original_names, stored_name
        f = self.manifest['files'][0]
        f['asset'] = {'name':'app.ipa'}
        with_original_names(self.manifest, self.tag+'-r1')
        self.assertEqual(stored_name(f), 'app.ipa')
        incoming = self.root/'named'
        incoming.mkdir()
        (incoming/'manifest.json').write_text(json.dumps(self.manifest))
        (incoming/'app.ipa').write_bytes(b'asset')
        self.assertEqual(restore(incoming, self.root/'named-restore'),1)
        del f['archive_name']
        for name in ('../app.ipa','manifest.json','CON.zip','asset-1-2.bin','a*.ipa'):
            f['asset']['name']=name
            with_original_names(self.manifest,self.tag+'-r1')
            self.assertEqual(stored_name(f),'asset-1-2.bin')
        f['archive_name']='../app.ipa'
        with self.assertRaises(ValueError):
            stored_name(f)

    def test_case_insensitive_duplicate_names_fall_back(self):
        from remote_archive import with_original_names, stored_name
        a=self.manifest['files'][0]
        a['asset']={'name':'APP.ipa'}
        b={**a,'path':'assets/1/3','asset':{'name':'app.ipa'}}
        self.manifest['files'].append(b)
        with_original_names(self.manifest,self.tag+'-r1')
        self.assertEqual([stored_name(x) for x in self.manifest['files']],['asset-1-2.bin','asset-1-3.bin'])


class VisibilityIdentityTests(unittest.TestCase):
    def test_explicit_public_marker_and_fail_closed_on_visibility_drift(self):
        from remote_archive import identity
        source = 'example/project'
        target = target_name(source)
        marker = 'RepoVault source: ' + source
        def check(private, description):
            def call(path):
                if path.endswith('/actions/permissions'):
                    return {'enabled': False}
                return {'full_name': 'OpenSource-Vault/' + target, 'private': private,
                        'fork': False, 'archived': False, 'disabled': False, 'description': description}
            return identity(source, target, call)
        check(True, marker)
        check(False, marker + '; visibility: public')
        with self.assertRaises(ValueError):
            check(False, marker)
        with self.assertRaises(ValueError):
            check(True, marker + '; visibility: public')
