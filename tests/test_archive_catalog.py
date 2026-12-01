import hashlib
import json
import pathlib
import sys
import unittest
from unittest.mock import patch
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1] / 'scripts'))
import archive_catalog
import remote_archive

class CatalogTests(unittest.TestCase):
    def setUp(self):
        self.source='example/project'
        self.target=remote_archive.target_name(self.source)
        self.sha=hashlib.sha256(b'abc').hexdigest()
        self.raw=json.dumps({'version':1,'source':self.source,'releases':[{'id':1}],
            'files':[{'path':'assets/1/2','size':3,'sha256':self.sha,'asset':{'id':2,'size':3}}]}).encode()
        self.assets=[{'name':'manifest.json','size':len(self.raw),'digest':'sha256:'+hashlib.sha256(self.raw).hexdigest(),'state':'uploaded'},
                     {'id':9,'name':'asset-1-2.bin','size':3,'digest':'sha256:'+self.sha,'state':'uploaded'}]
        self.row={'id':8,'tag_name':'repovault-archive-1-1-r1','draft':False,'assets':self.assets}
        self.calls=0
    def call(self,path):
        if '/releases?' in path: return [self.row]
        if '/assets?' in path: return self.assets
        if path.endswith('/releases/8'): return self.row
        raise AssertionError(path)
    def download(self,*args):
        self.calls+=1
        return self.raw
    def catalog(self):
        with patch.object(remote_archive,'identity',return_value=('repos/test',{})):
            return archive_catalog.Catalog(self.source,self.target,self.call,self.download)
    def test_reuses_only_identical_digest_and_size(self):
        c=self.catalog()
        a={'id':2,'size':3,'digest':'sha256:'+self.sha}
        self.assertEqual(c.match(1,a)['archive_asset_id'],9)
        self.assertEqual(c.match(1,a)['sha256'],self.sha)
        self.assertEqual(self.calls,1)
        self.assertIsNone(c.match(1,{**a,'digest':'sha256:'+'f'*64}))
        self.assertIsNone(c.match(1,{**a,'size':4}))
    def test_missing_upstream_digest_requires_download(self):
        c=self.catalog()
        a={'id':2,'size':3}
        self.assertIsNone(c.match(1,a))
        self.assertEqual(self.calls,0)
        self.assertIsNotNone(c.match(1,a,self.sha))
    def test_bad_remote_digest_rejected(self):
        self.assets[1]['digest']='sha256:'+'f'*64
        self.assertIsNone(self.catalog().match(1,{'id':2,'size':3,'digest':'sha256:'+self.sha}))
    def test_tampered_manifest_rejected(self):
        c=self.catalog()
        self.raw+=b' '
        self.assertIsNone(c.match(1,{'id':2,'size':3,'digest':'sha256:'+self.sha}))
    def test_draft_not_reused(self):
        self.row['draft']=True
        c=self.catalog()
        self.assertFalse(c.has_candidates(1,2))
        self.assertIsNone(c.match(1,{'id':2,'size':3,'digest':'sha256:'+self.sha}))
    def test_network_failure_not_treated_as_absence(self):
        c=self.catalog()
        def unavailable(*args): raise OSError('network')
        c.download=unavailable
        with self.assertRaises(OSError): c.match(1,{'id':2,'size':3,'digest':'sha256:'+self.sha})


    def test_named_archive_reused_by_ids_not_filename(self):
        data=json.loads(self.raw)
        data['files'][0]['asset']['name']='app.ipa'
        data['files'][0]['archive_name']='app.ipa'
        self.raw=json.dumps(data).encode()
        self.assets[0].update(size=len(self.raw),digest='sha256:'+hashlib.sha256(self.raw).hexdigest())
        self.assets[1]['name']='app.ipa'
        c=self.catalog()
        self.assertTrue(c.has_candidates(1,2))
        self.assertEqual(c.match(1,{'id':2,'size':3,'digest':'sha256:'+self.sha})['archive_asset_id'],9)
        self.assertIsNone(c.match(1,{'id':3,'size':3,'digest':'sha256:'+self.sha}))
