import hashlib
import io
import json
import pathlib
import sys
import unittest
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]/'scripts'))
import release_batch
import remote_archive

class BatchTests(unittest.TestCase):
    def test_versions_independent_and_oversize_split(self):
        rows=[{'id':1,'tag_name':'v1'},{'id':2,'tag_name':'v2'},{'id':3,'tag_name':'v3'}]
        def opener(url):
            if '/assets?' in url:
                rid=int(url.split('/releases/')[1].split('/')[0])
                sizes={1:[2],2:[release_batch.PER_SNAPSHOT+1,3],3:[4]}[rid]
                return io.BytesIO(json.dumps([{'id':rid*10+i+1,'size':s} for i,s in enumerate(sizes)]).encode())
            return io.BytesIO(json.dumps(rows).encode())
        saved=[]
        def backup(source,dest,budget,opener,release_id,selected_asset):
            sizes={1:2,2:3,3:4}
            rid=release_id;aid=selected_asset or rid*10+1
            dest.mkdir()
            data={'version':1,'source':source,'releases':[rows[rid-1]],'files':[]}
            rel=f'assets/{rid}/{aid}';path=dest/rel;path.parent.mkdir(parents=True)
            b=b'x'*sizes[rid];path.write_bytes(b)
            data['files']=[{'path':rel,'size':len(b),'sha256':hashlib.sha256(b).hexdigest()}]
            (dest/'manifest.json').write_text(json.dumps(data))
            return data
        def publish(source,target,dest,tag,title=None):
            saved.append(tag);return {'state':'published','url':'https://github.com/example/mirror/releases/tag/'+tag}
        source='example/project'
        report=release_batch.archive_batch(source,remote_archive.target_name(source),'repovault-archive-1-1',opener=opener,publisher=publish,backup=backup,verify_identity=lambda *args:None)
        self.assertEqual([x['state'] for x in report['batch_results']],['complete','partial','complete'])
        self.assertEqual(saved,['repovault-archive-1-1-r1','repovault-archive-1-1-r2-a22','repovault-archive-1-1-r3','repovault-archive-1-1'])
        self.assertIn('index_url',report)

    def test_resume_skips_confirmed_bytes_and_publishes_missing_only(self):
        digest=hashlib.sha256(b'abc').hexdigest()
        def opener(url):
            data=[{'id':1,'tag_name':'v1'}] if '/assets?' not in url else [{'id':2,'size':3,'digest':'sha256:'+digest},{'id':3,'size':3}]
            return io.BytesIO(json.dumps(data).encode())
        class Catalog:
            def has_candidates(self,rid,aid): return aid==2
            def match(self,rid,asset,digest=None):
                return {'url':'https://github.com/example/mirror/releases/tag/old','sha256':'a'*64} if asset['id']==2 else None
        downloaded=[];saved=[]
        def backup(source,dest,budget,opener,release_id,selected_asset):
            downloaded.append(selected_asset);dest.mkdir()
            rel=f'assets/{release_id}/{selected_asset}'
            p=dest/rel;p.parent.mkdir(parents=True);p.write_bytes(b'abc')
            data={'version':1,'source':source,'releases':[{'id':1}],'files':[{'path':rel,'size':3,'sha256':digest}]}
            (dest/'manifest.json').write_text(json.dumps(data));return data
        def publish(source,target,dest,tag,title=None):
            saved.append(tag);return {'state':'published','url':'https://github.com/example/mirror/releases/tag/'+tag}
        source='example/project'
        result=release_batch.archive_batch(source,remote_archive.target_name(source),'repovault-archive-2-1',opener=opener,publisher=publish,backup=backup,verify_identity=lambda *a:None,catalog=Catalog())
        self.assertEqual(downloaded,[3]);self.assertEqual(saved,['repovault-archive-2-1-r1-a3','repovault-archive-2-1'])
        self.assertEqual(result['batch_results'][0]['state'],'complete')
        self.assertEqual(result['reused_parts'],1)

    def test_single_asset_reuses_only_selected_identity(self):
        digest=hashlib.sha256(b'abc').hexdigest()
        def opener(url):
            if '/assets?' in url:
                data=[{'id':2,'size':3,'digest':'sha256:'+digest},{'id':3,'size':4}]
            else:
                data={'id':1,'tag_name':'v1','draft':False}
            return io.BytesIO(json.dumps(data).encode())
        class Catalog:
            def has_candidates(self,rid,aid): return True
            def match(self,rid,asset,digest=None):
                assert rid==1 and asset['id']==2
                return {'url':'https://github.com/example/mirror/releases/tag/old','sha256':'a'*64}
        saved=[]
        def publish(source,target,dest,tag,title=None):
            saved.append(tag);return {'state':'published','url':'https://github.com/example/mirror/releases/tag/'+tag}
        def no_download(*args,**kwargs): raise AssertionError('Reused asset must not download')
        source='example/project';target=remote_archive.target_name(source)
        result=release_batch.archive_batch(source,target,'repovault-archive-3-1',[1],opener=opener,publisher=publish,backup=no_download,verify_identity=lambda *a:None,catalog=Catalog(),selected_asset=2)
        self.assertEqual(result['reused_parts'],1)
        self.assertEqual(result['scope']['selected_asset'],2)
        self.assertEqual(saved,['repovault-archive-3-1'])
        self.assertEqual(result['batch_results'][0]['parts'][0]['asset_id'],2)
        self.assertEqual(result['batch_results'][0]['state'],'complete')
        with self.assertRaises(ValueError):
            release_batch.archive_batch(source,target,'repovault-archive-3-1',publish=False,selected_asset=2)
