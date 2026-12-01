import hashlib
import json
import pathlib
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'scripts'))
import release_recovery
import remote_archive

class RecoveryTests(unittest.TestCase):
    def setUp(self):
        self.source='example/project'
        self.target=remote_archive.target_name(self.source)
        self.tag='repovault-archive-1-1-r2'
        self.data=b'abc'
        self.manifest={'version':1,'source':self.source,'releases':[{'id':2}],
            'files':[{'path':'assets/2/3','size':3,'sha256':hashlib.sha256(self.data).hexdigest()}]}
        self.row={'id':8,'tag_name':self.tag,'draft':False}
        self.downloaded=[]
    def files(self):
        return {'manifest.json':json.dumps(self.manifest).encode(),'asset-2-3.bin':self.data}
    def api(self,path):
        if '/assets?' in path:
            return [{'name':name,'size':len(data),'digest':'sha256:'+hashlib.sha256(data).hexdigest(),'state':'uploaded'} for name,data in self.files().items()]
        if '/releases/' in path: return self.row
        raise AssertionError(path)
    def fetch(self,target,tag,name,folder,limit):
        self.downloaded.append(name)
        (folder/name).write_bytes(self.files()[name])
    def run_recovery(self,fetch=None):
        with patch.object(remote_archive,'identity',return_value=('repos/test',{})):
            return release_recovery.recover(self.source,self.target,self.tag,self.api,fetch or self.fetch)
    def test_restores_real_bytes_in_isolated_directory(self):
        result=self.run_recovery()
        self.assertEqual(result['state'],'restored_and_verified')
        self.assertEqual(result['files'],1)
        self.assertEqual(result['bytes'],3)
    def test_rejects_changed_download(self):
        def bad(target,tag,name,folder,limit):
            self.fetch(target,tag,name,folder,limit)
            if name.endswith('.bin'): (folder/name).write_bytes(b'bad')
        with self.assertRaisesRegex(ValueError,'SHA-256'): self.run_recovery(bad)
    def test_rejects_draft_and_index(self):
        self.row['draft']=True
        with self.assertRaisesRegex(ValueError,'published'): self.run_recovery()
        self.row['draft']=False
        self.manifest['scope']={'kind':'release_batch_index'}
        with self.assertRaisesRegex(ValueError,'index'): self.run_recovery()
    def test_refuses_unsafe_path(self):
        self.manifest['files'][0]['path']='../../outside'
        with self.assertRaisesRegex(ValueError,'path'): self.run_recovery()


    def test_named_archive_independent_recovery(self):
        f=self.manifest['files'][0]
        f['asset']={'id':3,'size':3,'name':'app.ipa'}
        f['archive_name']='app.ipa'
        self.files=lambda:{'manifest.json':json.dumps(self.manifest).encode(),'app.ipa':self.data}
        self.assertEqual(self.run_recovery()['state'],'restored_and_verified')
        self.assertIn('app.ipa',self.downloaded)
