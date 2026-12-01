"""Read-only recovery of a published archive, without consulting upstream."""
import argparse
import hashlib
import json
import pathlib
import re
import resource
import subprocess
import tempfile
import remote_archive
import releases

TAG = re.compile(r'repovault-archive-[1-9][0-9]*-[1-9][0-9]*(?:-r[1-9][0-9]*(?:-a[1-9][0-9]*)?)?')
SHA = re.compile(r'sha256:[0-9a-f]{64}')
MAX_MANIFEST = 8 * 1024 * 1024
MAX_BYTES = 512 * 1024 * 1024


def allowed_name(name):
    return isinstance(name, str) and (re.fullmatch(r'manifest\.json|asset-[1-9][0-9]*-[1-9][0-9]*\.bin', name) or remote_archive.safe_original_name(name))


def download(target, tag, name, folder, limit):
    if not TAG.fullmatch(tag) or not allowed_name(name):
        raise ValueError('Invalid recovery filename or tag')
    def bound():
        # Hosted Linux runner: enforce a per-file ceiling even if remote metadata changes.
        resource.setrlimit(resource.RLIMIT_FSIZE, (max(1, limit), max(1, limit)))
    subprocess.run(['gh', 'release', 'download', tag, '--repo', 'OpenSource-Vault/' + target,
                    '--pattern', name, '--dir', str(folder)], check=True, timeout=180,
                   stdout=subprocess.DEVNULL, preexec_fn=bound)


def recover(source, target, tag, call=remote_archive.api, fetch=download):
    if not TAG.fullmatch(tag):
        raise ValueError('Invalid archive tag')
    base, repo = remote_archive.identity(source, target, call)
    release = call(base + '/releases/tags/' + tag)
    rid = release.get('id')
    if type(rid) is not int or rid <= 0 or release.get('tag_name') != tag or release.get('draft') is not False:
        raise ValueError('Archive is not a verified published Release')
    assets = call(base + '/releases/' + str(rid) + '/assets?per_page=100')
    if not isinstance(assets, list) or not 1 <= len(assets) <= 100:
        raise ValueError('Invalid asset list')
    items = {}
    for a in assets:
        name, size, digest = a.get('name'), a.get('size'), a.get('digest')
        if (not isinstance(name, str) or not re.fullmatch(r'manifest\.json|asset-[1-9][0-9]*-[1-9][0-9]*\.bin', name)
                or name in items or type(size) is not int or size < 0
                or not isinstance(digest, str) or not SHA.fullmatch(digest) or a.get('state') != 'uploaded'):
            raise ValueError('Invalid remote asset metadata')
        items[name] = (size, digest)
    if 'manifest.json' not in items or not 0 < items['manifest.json'][0] <= MAX_MANIFEST:
        raise ValueError('Missing or oversized manifest')
    if sum(size for name, (size, _) in items.items() if name != 'manifest.json') > MAX_BYTES:
        raise ValueError('Archive exceeds recovery byte budget')
    with tempfile.TemporaryDirectory(prefix='repovault-restore-') as temp:
        root = pathlib.Path(temp)
        incoming = root / 'download'
        incoming.mkdir()
        def get(name):
            size, digest = items[name]
            fetch(target, tag, name, incoming, size)
            p = incoming / name
            if p.is_symlink() or not p.is_file() or p.stat().st_size != size or 'sha256:' + releases.digest_file(p) != digest:
                raise ValueError('Downloaded bytes failed SHA-256: ' + name)
            return p
        data = json.loads(get('manifest.json').read_text(encoding='utf-8'))
        if data.get('source') != source or data.get('version') != 1 or not isinstance(data.get('files'), list):
            raise ValueError('Manifest source or version mismatch')
        if data.get('scope', {}).get('kind') == 'release_batch_index' or not data['files']:
            raise ValueError('Choose a published snapshot with actual attachments, not an index')
        remote_archive.validate_names(data['files'])
        names = {}
        for f in data['files']:
            name = remote_archive.stored_name(f)
            if name in names or type(f.get('size')) is not int or f['size'] < 0 or not isinstance(f.get('sha256'), str):
                raise ValueError('Invalid file entry')
            names[name] = (f['size'], 'sha256:' + f['sha256'])
        if names != {k:v for k,v in items.items() if k != 'manifest.json'}:
            raise ValueError('Manifest does not match published assets')
        for name in names:
            get(name)
        restored = root / 'restored'
        count = remote_archive.restore(incoming, restored)
        _, expected = remote_archive.expected_files(restored)
        if count != len(names):
            raise ValueError('Restored file count mismatch')
        # Recheck identity and the same release metadata after download.
        remote_archive.identity(source, target, call)
        current = call(base + '/releases/' + str(rid))
        if current.get('id') != rid or current.get('tag_name') != tag or current.get('draft') is not False:
            raise ValueError('Release changed during recovery')
        remote_archive.verify_remote(base, rid, expected, call)
        return {'state':'restored_and_verified', 'source':source, 'target':target, 'tag':tag,
                'archive_release_id':rid, 'files':count, 'bytes':sum(s for s,_ in names.values()),
                'manifest_sha256':items['manifest.json'][1][7:]}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('source')
    p.add_argument('target')
    p.add_argument('tag')
    a = p.parse_args()
    print(json.dumps(recover(a.source, a.target, a.tag), ensure_ascii=False))


if __name__ == '__main__':
    main()
