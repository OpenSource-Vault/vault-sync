import hashlib
import pathlib
import sys
import tempfile
import unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
from lfs_archive import archive_objects,restore,object_path


class LFSArchiveTests(unittest.TestCase):
    def test_offline_archive_and_restore(self):
        with tempfile.TemporaryDirectory() as d:
            root=pathlib.Path(d)
            objects=root/'local'
            oid=hashlib.sha256(b'example').hexdigest()
            path=object_path(objects,oid)
            path.parent.mkdir(parents=True)
            path.write_bytes(b'example')
            target=root/'archive'
            self.assertEqual(archive_objects([oid,oid],objects,target),{'objects':1,'bytes':7})
            dest=root/'restored'
            self.assertEqual(restore(target,dest),{'objects':1,'bytes':7})
            self.assertEqual(object_path(dest,oid).read_bytes(),b'example')
            with self.assertRaises(FileExistsError):
                restore(target,dest)
            with self.assertRaises(ValueError):
                archive_objects([oid],objects,root/'overbudget',6)
            self.assertFalse((root/'overbudget').exists())
            object_path(target/'objects',oid).write_bytes(b'corrupt')
            with self.assertRaises(ValueError):
                restore(target,root/'bad')
            self.assertFalse((root/'bad').exists())
