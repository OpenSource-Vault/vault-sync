"""Verified remote archive inventory. Never trust a job result or filename alone."""
import hashlib
import json
import pathlib
import re
import subprocess
import tempfile
import remote_archive

TAG = re.compile(r'repovault-archive-[1-9][0-9]*-[1-9][0-9]*(?:-r[1-9][0-9]*(?:-a[1-9][0-9]*)?)?')
SHA = re.compile(r'[0-9a-f]{64}')
MAX_MANIFEST = 8 * 1024 * 1024
MAX_PAGES = 5


def download_manifest(target, tag):
    if not TAG.fullmatch(tag):
        raise ValueError('Invalid archive tag')
    with tempfile.TemporaryDirectory(prefix='repovault-catalog-') as tmp:
        subprocess.run(['gh', 'release', 'download', tag, '--repo',
                        'OpenSource-Vault/' + target, '--pattern', 'manifest.json',
                        '--dir', tmp], check=True, timeout=60, stdout=subprocess.DEVNULL)
        with (pathlib.Path(tmp) / 'manifest.json').open('rb') as f:
            raw = f.read(MAX_MANIFEST + 1)
        if len(raw) > MAX_MANIFEST:
            raise ValueError('Remote manifest exceeds limit')
        return raw


class Catalog:
    def __init__(self, source, target, call=remote_archive.api, download=download_manifest):
        self.source, self.target, self.call, self.download = source, target, call, download
        self.base, _ = remote_archive.identity(source, target, call)
        self.candidates = {}
        self.named_candidates = {}
        self.checked = {}
        self.rows = []
        self.rejected = 0
        self.truncated = False
        for page in range(1, MAX_PAGES + 1):
            rows = call(self.base + '/releases?per_page=100&page=' + str(page))
            if not isinstance(rows, list) or len(rows) > 100:
                raise ValueError('Invalid remote release catalog')
            for row in rows:
                tag = row.get('tag_name', '')
                if row.get('draft') is not False or not isinstance(tag, str) or not TAG.fullmatch(tag):
                    continue
                if type(row.get('id')) is not int or row['id'] <= 0:
                    continue
                assets = row.get('assets')
                if not isinstance(assets, list):
                    continue
                for asset in assets:
                    name = asset.get('name', '')
                    if isinstance(name, str) and re.fullmatch(r'asset-[1-9][0-9]*-[1-9][0-9]*\.bin', name):
                        self.candidates.setdefault(name, []).append(row)
                    elif remote_archive.safe_original_name(name):
                        scoped = re.search(r'-r([1-9][0-9]*)(?:-a[1-9][0-9]*)?
            if len(rows) < 100:
                break
        else:
            self.truncated = True
        # A truncated catalog provides no evidence of absence. Do not blindly reupload.
        if self.truncated:
            raise ValueError('Remote catalog exceeds 500 releases; manual inventory required')

    def has_candidates(self, rid, aid):
        return bool(self.candidates.get('asset-%d-%d.bin' % (rid, aid)) or self.named_candidates.get(rid))

    def inspect(self, row):
        rid, tag = row['id'], row['tag_name']
        if rid in self.checked:
            return self.checked[rid]
        # Check the complete current asset inventory, not just cached list fields.
        current = self.call(self.base + '/releases/' + str(rid))
        if current.get('id') != rid or current.get('tag_name') != tag or current.get('draft') is not False:
            raise ValueError('Remote archive identity changed')
        assets = self.call(self.base + '/releases/' + str(rid) + '/assets?per_page=100')
        if not isinstance(assets, list) or not 1 <= len(assets) <= 100:
            raise ValueError('Invalid remote asset inventory')
        by_name = {}
        for a in assets:
            name = a.get('name')
            if not isinstance(name, str) or name in by_name:
                raise ValueError('Duplicate remote asset')
            by_name[name] = a
        meta = by_name.get('manifest.json', {})
        size, digest = meta.get('size'), meta.get('digest')
        if (meta.get('state') != 'uploaded' or type(size) is not int or not 0 < size <= MAX_MANIFEST
                or not isinstance(digest, str) or not re.fullmatch(r'sha256:[0-9a-f]{64}', digest)):
            raise ValueError('Manifest integrity metadata missing')
        raw = self.download(self.target, tag)
        if len(raw) != size or 'sha256:' + hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError('Remote manifest digest mismatch')
        data = json.loads(raw)
        if data.get('version') != 1 or data.get('source') != self.source or not isinstance(data.get('files'), list):
            raise ValueError('Manifest source or format mismatch')
        if len(data['files']) > 99 or not isinstance(data.get('releases'), list):
            raise ValueError('Invalid remote manifest structure')
        release_ids = {r.get('id') for r in data['releases'] if isinstance(r, dict)}
        remote_archive.validate_names(data['files'])
        verified, physical = {}, set()
        for item in data['files']:
            path = item['path']
            name = remote_archive.stored_name(item)
            canonical = remote_archive.flat_name(path)
            _, release_id, asset_id = path.split('/')
            release_id, asset_id = int(release_id), int(asset_id)
            sha, n = item['sha256'], item['size']
            original = item.get('asset')
            if (canonical in verified or release_id not in release_ids or not isinstance(sha, str)
                    or not SHA.fullmatch(sha) or type(n) is not int or n < 0
                    or not isinstance(original, dict) or original.get('id') != asset_id
                    or original.get('size') != n):
                raise ValueError('Manifest asset identity mismatch')
            remote = by_name.get(name, {})
            if remote.get('state') != 'uploaded' or remote.get('size') != n or remote.get('digest') != 'sha256:' + sha:
                raise ValueError('Remote asset digest or size mismatch')
            physical.add(name)
            verified[canonical] = {'release_id': release_id, 'asset_id': asset_id, 'size': n, 'sha256': sha,
                              'archive_release_id': rid, 'archive_tag': tag,
                              'archive_asset_id': remote.get('id'),
                              'url': 'https://github.com/OpenSource-Vault/' + self.target + '/releases/tag/' + tag}
        if set(by_name) != physical | {'manifest.json'}:
            raise ValueError('Remote archive contains unexpected or missing assets')
        self.checked[rid] = verified
        return verified

    def match(self, rid, asset, digest=None):
        """Without authoritative upstream SHA, only reuse after hashing downloaded bytes."""
        aid, size = asset['id'], asset['size']
        upstream = asset.get('digest')
        if digest is None:
            if not isinstance(upstream, str) or not re.fullmatch(r'sha256:[0-9a-f]{64}', upstream):
                return None
            digest = upstream[7:]
        if not isinstance(digest, str) or not SHA.fullmatch(digest):
            raise ValueError('Invalid comparison digest')
        name = 'asset-%d-%d.bin' % (rid, aid)
        candidates = {r['id']:r for r in self.candidates.get(name, [])}
        candidates.update(self.named_candidates.get(rid, {}))
        for row in candidates.values():
            # Network errors are not absence: propagate. Invalid archives are not reused.
            try:
                item = self.inspect(row).get(name)
            except (ValueError, KeyError, TypeError):
                self.rejected += 1
                continue
            if item and item['size'] == size and item['sha256'] == digest:
                return dict(item)
        return None
, tag)
                        if not scoped:
                            raise ValueError('Named snapshot missing upstream release scope')
                        bucket = self.named_candidates.setdefault(int(scoped[1]), {})
                        bucket[row['id']] = row
            if len(rows) < 100:
                break
        else:
            self.truncated = True
        # A truncated catalog provides no evidence of absence. Do not blindly reupload.
        if self.truncated:
            raise ValueError('Remote catalog exceeds 500 releases; manual inventory required')

    def has_candidates(self, rid, aid):
        return bool(self.candidates.get('asset-%d-%d.bin' % (rid, aid)))

    def inspect(self, row):
        rid, tag = row['id'], row['tag_name']
        if rid in self.checked:
            return self.checked[rid]
        # Check the complete current asset inventory, not just cached list fields.
        current = self.call(self.base + '/releases/' + str(rid))
        if current.get('id') != rid or current.get('tag_name') != tag or current.get('draft') is not False:
            raise ValueError('Remote archive identity changed')
        assets = self.call(self.base + '/releases/' + str(rid) + '/assets?per_page=100')
        if not isinstance(assets, list) or not 1 <= len(assets) <= 100:
            raise ValueError('Invalid remote asset inventory')
        by_name = {}
        for a in assets:
            name = a.get('name')
            if not isinstance(name, str) or name in by_name:
                raise ValueError('Duplicate remote asset')
            by_name[name] = a
        meta = by_name.get('manifest.json', {})
        size, digest = meta.get('size'), meta.get('digest')
        if (meta.get('state') != 'uploaded' or type(size) is not int or not 0 < size <= MAX_MANIFEST
                or not isinstance(digest, str) or not re.fullmatch(r'sha256:[0-9a-f]{64}', digest)):
            raise ValueError('Manifest integrity metadata missing')
        raw = self.download(self.target, tag)
        if len(raw) != size or 'sha256:' + hashlib.sha256(raw).hexdigest() != digest:
            raise ValueError('Remote manifest digest mismatch')
        data = json.loads(raw)
        if data.get('version') != 1 or data.get('source') != self.source or not isinstance(data.get('files'), list):
            raise ValueError('Manifest source or format mismatch')
        if len(data['files']) > 99 or not isinstance(data.get('releases'), list):
            raise ValueError('Invalid remote manifest structure')
        release_ids = {r.get('id') for r in data['releases'] if isinstance(r, dict)}
        verified = {}
        for item in data['files']:
            path = item['path']
            name = remote_archive.flat_name(path)
            _, release_id, asset_id = path.split('/')
            release_id, asset_id = int(release_id), int(asset_id)
            sha, n = item['sha256'], item['size']
            original = item.get('asset')
            if (name in verified or release_id not in release_ids or not isinstance(sha, str)
                    or not SHA.fullmatch(sha) or type(n) is not int or n < 0
                    or not isinstance(original, dict) or original.get('id') != asset_id
                    or original.get('size') != n):
                raise ValueError('Manifest asset identity mismatch')
            remote = by_name.get(name, {})
            if remote.get('state') != 'uploaded' or remote.get('size') != n or remote.get('digest') != 'sha256:' + sha:
                raise ValueError('Remote asset digest or size mismatch')
            verified[name] = {'release_id': release_id, 'asset_id': asset_id, 'size': n, 'sha256': sha,
                              'archive_release_id': rid, 'archive_tag': tag,
                              'archive_asset_id': remote.get('id'),
                              'url': 'https://github.com/OpenSource-Vault/' + self.target + '/releases/tag/' + tag}
        if set(by_name) != set(verified) | {'manifest.json'}:
            raise ValueError('Remote archive contains unexpected or missing assets')
        self.checked[rid] = verified
        return verified

    def match(self, rid, asset, digest=None):
        """Without authoritative upstream SHA, only reuse after hashing downloaded bytes."""
        aid, size = asset['id'], asset['size']
        upstream = asset.get('digest')
        if digest is None:
            if not isinstance(upstream, str) or not re.fullmatch(r'sha256:[0-9a-f]{64}', upstream):
                return None
            digest = upstream[7:]
        if not isinstance(digest, str) or not SHA.fullmatch(digest):
            raise ValueError('Invalid comparison digest')
        name = 'asset-%d-%d.bin' % (rid, aid)
        for row in self.candidates.get(name, []):
            # Network errors are not absence: propagate. Invalid archives are not reused.
            try:
                item = self.inspect(row).get(name)
            except (ValueError, KeyError, TypeError):
                self.rejected += 1
                continue
            if item and item['size'] == size and item['sha256'] == digest:
                return dict(item)
        return None
