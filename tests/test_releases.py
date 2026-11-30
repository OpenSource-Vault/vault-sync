import hashlib
import io
import json
import pathlib
import sys
import tempfile
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'scripts'))
from releases import backup, verify, check_url


class ReleaseTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.dest = pathlib.Path(self.tmp.name) / 'snapshot'
        self.data = b'example release attachment'
        self.asset = {'id': 2, 'name': '../sample.zip', 'size': len(self.data), 'digest': 'sha256:' + hashlib.sha256(self.data).hexdigest(), 'browser_download_url': 'https://github.com/example/project/releases/download/v1/sample.zip'}

    def open(self, url):
        if '/assets?' in url:
            return io.BytesIO(json.dumps([self.asset]).encode())
        if '/releases?' in url:
            return io.BytesIO(b'[{"id": 1, "tag_name": "v1"}]')
        return io.BytesIO(self.data)

    def test_snapshot_and_no_overwrite(self):
        backup('example/project', self.dest, 1000, self.open)
        self.assertEqual(verify(self.dest), 1)
        self.assertEqual((self.dest / 'assets/1/2').read_bytes(), self.data)
        with self.assertRaises(FileExistsError):
            backup('example/project', self.dest, 1000, self.open)

    def test_corruption_detected(self):
        backup('example/project', self.dest, 1000, self.open)
        (self.dest / 'assets/1/2').write_bytes(b'x' * len(self.data))
        with self.assertRaises(ValueError):
            verify(self.dest)

    def test_limit(self):
        with self.assertRaises(ValueError):
            backup('example/project', self.dest, 1, self.open)
        self.assertFalse((self.dest / 'manifest.json').exists())

    def test_wrong_digest(self):
        self.asset['digest'] = 'sha256:' + '0' * 64
        with self.assertRaises(ValueError):
            backup('example/project', self.dest, 1000, self.open)
        self.assertFalse((self.dest / 'manifest.json').exists())

    def test_truncated(self):
        self.asset['size'] += 1
        with self.assertRaises(ValueError):
            backup('example/project', self.dest, 1000, self.open)

    def test_untrusted_host(self):
        for url in ('https://evil.example/file', 'http://github.com/file', 'https://github.com@evil.example/file'):
            with self.assertRaises(ValueError):
                check_url(url)

    def test_select_one_asset_and_record_scope(self):
        original = self.open
        def open_selected(url):
            if url.endswith('/releases/1'):
                return io.BytesIO(b'{"id":1,"tag_name":"v1","draft":false}')
            if '/assets?' in url:
                huge = dict(self.asset, id=3, size=999999999)
                return io.BytesIO(json.dumps([huge,self.asset]).encode())
            return original(url)
        result = backup('example/project', self.dest, 1000, open_selected, release_id=1, selected_asset=2)
        self.assertEqual(result['scope'], {'release_id':1,'asset_id':2})
        self.assertEqual(verify(self.dest),1)

    def test_missing_selected_asset_does_not_claim_success(self):
        original = self.open
        def open_selected(url):
            if url.endswith('/releases/1'):
                return io.BytesIO(b'{"id":1}')
            return original(url)
        with self.assertRaisesRegex(ValueError,'Selected asset'):
            backup('example/project', self.dest, 1000, open_selected, release_id=1, selected_asset=999)
        self.assertFalse((self.dest/'manifest.json').exists())


class MetadataCacheTests(unittest.TestCase):
    def test_cache_metadata_but_not_asset_bytes(self):
        import io
        from releases import cached_metadata
        calls = []
        def opener(url):
            calls.append(url)
            return io.BytesIO(b'[]')
        read = cached_metadata(opener)
        api = 'https://api.github.com/repos/example/project/releases/1/assets?per_page=100&page=1'
        asset = 'https://github.com/example/project/releases/download/v1/a.zip'
        for _ in range(3):
            with read(api) as f: self.assertEqual(f.read(), b'[]')
            with read(asset) as f: self.assertEqual(f.read(), b'[]')
        self.assertEqual(calls.count(api), 1)
        self.assertEqual(calls.count(asset), 3)
