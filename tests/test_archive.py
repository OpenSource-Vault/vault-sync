import hashlib
import json
import pathlib
import sys
import tempfile
import unittest
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'scripts'))
from archive import ingest, restore


class ArchiveTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = pathlib.Path(self.tmp.name).resolve()
        self.source = self.root / 'source'
        self.vault = self.root / 'vault'
        self.data = b'release attachment'
        self.sha = hashlib.sha256(self.data).hexdigest()
        self.file = self.source / 'assets/1/2'
        self.file.parent.mkdir(parents=True)
        self.file.write_bytes(self.data)
        self.manifest = {'version': 1, 'files': [{'path': 'assets/1/2', 'sha256': self.sha, 'size': len(self.data)}]}
        self.save_manifest()

    def save_manifest(self):
        (self.source / 'manifest.json').write_text(json.dumps(self.manifest))

    def test_dedup_and_restore_without_source(self):
        ingest(self.source, self.vault, 'first')
        ingest(self.source, self.vault, 'second')
        self.assertEqual(len(list((self.vault / 'objects').glob('*/*'))), 1)
        self.file.unlink()
        dest = self.root / 'restored'
        self.assertEqual(restore(self.vault, 'first', dest), 1)
        self.assertEqual((dest / 'assets/1/2').read_bytes(), self.data)

    def test_no_overwrite(self):
        ingest(self.source, self.vault, 'first')
        with self.assertRaises(FileExistsError):
            ingest(self.source, self.vault, 'first')
        dest = self.root / 'restored'
        restore(self.vault, 'first', dest)
        with self.assertRaises(FileExistsError):
            restore(self.vault, 'first', dest)

    def test_corrupt_object_rejected(self):
        ingest(self.source, self.vault, 'first')
        (self.vault / 'objects' / self.sha[:2] / self.sha).write_bytes(b'X' * len(self.data))
        with self.assertRaises(ValueError):
            restore(self.vault, 'first', self.root / 'restored')
        with self.assertRaises(ValueError):
            ingest(self.source, self.vault, 'second')
        self.assertFalse((self.vault / 'snapshots/second.json').exists())

    def test_unsafe_path_rejected(self):
        self.manifest['files'][0]['path'] = '../escape'
        self.save_manifest()
        with self.assertRaises(ValueError):
            ingest(self.source, self.vault, 'first')
