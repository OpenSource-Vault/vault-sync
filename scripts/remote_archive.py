"""Append-only protected GitHub Release snapshots. No upstream code is executed."""
import argparse
import hashlib
import json
import os
import pathlib
import re
import shutil
import subprocess
import tempfile
import urllib.parse
import releases


def api(endpoint, method='GET', payload=None, file=None):
    args = ['gh', 'api', '--hostname', 'github.com', '--method', method,
            '-H', 'X-GitHub-Api-Version: 2022-11-28', endpoint]
    data = None
    if payload is not None:
        args += ['--input', '-']
        data = json.dumps(payload).encode()
    if file is not None:
        args += ['-H', 'Content-Type: application/octet-stream', '--input', str(file)]
    result = subprocess.run(args, input=data, stdout=subprocess.PIPE, check=True, timeout=300)
    return json.loads(result.stdout)


def target_name(source):
    if not re.fullmatch(r'[a-z0-9][a-z0-9-]{0,38}/[a-z0-9_.-]{1,100}', source) or source.split('/')[1] in ('.', '..'):
        raise ValueError('Invalid canonical public source')
    return 'mirror-' + source.replace('/', '-')[:70] + '-' + hashlib.sha256(source.encode()).hexdigest()[:16]


def identity(source, target, call=api):
    if target != target_name(source) or source == 'opensource-vault/' + target:
        raise ValueError('Target identity mismatch')
    base = 'repos/OpenSource-Vault/' + target
    repo = call(base)
    marker = 'RepoVault source: ' + source
    authorized = ((repo.get('private') is True and repo.get('description') == marker)
                  or (repo.get('private') is False and repo.get('description') == marker + '; visibility: public'))
    if (repo.get('full_name', '').lower() != ('OpenSource-Vault/' + target).lower()
            or not authorized or repo.get('fork') is not False
            or repo.get('archived') is not False or repo.get('disabled') is not False):
        raise ValueError('Target must be the exact independent authorized mirror')
    if call(base + '/actions/permissions').get('enabled') is not False:
        raise ValueError('Target Actions must be disabled')
    return base, repo


def flat_name(relative):
    if not re.fullmatch(r'assets/[1-9][0-9]*/[1-9][0-9]*', relative):
        raise ValueError('Invalid asset path')
    return 'asset-' + relative[len('assets/'):].replace('/', '-') + '.bin'


def safe_original_name(name):
    return (isinstance(name, str) and re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9._-]{0,179}', name)
            and not name.endswith('.') and name.lower() != 'manifest.json'
            and not re.fullmatch(r'asset-[1-9][0-9]*-[1-9][0-9]*\.bin', name, re.I)
            and name.split('.')[0].upper() not in {'CON','PRN','AUX','NUL',*[f'COM{i}' for i in range(1,10)],*[f'LPT{i}' for i in range(1,10)]})


def stored_name(item):
    legacy = flat_name(item['path'])
    if 'archive_name' not in item:
        return legacy
    name = item['archive_name']
    if not safe_original_name(name) or not isinstance(item.get('asset'), dict) or item['asset'].get('name') != name:
        raise ValueError('Invalid original archive filename mapping')
    return name


def validate_names(files):
    paths, names = set(), set()
    for item in files:
        name = stored_name(item)
        if item['path'] in paths or name.lower() in names:
            raise ValueError('Duplicate archive path or filename')
        paths.add(item['path'])
        names.add(name.lower())


def with_original_names(data, tag):
    # Only use exact names in a single upstream release snapshot; batch indexes stay unchanged.
    scope = re.fullmatch(r'repovault-archive-[1-9][0-9]*-[1-9][0-9]*-r([1-9][0-9]*)(?:-a([1-9][0-9]*))?', tag)
    if not scope or any(not f['path'].startswith('assets/'+scope[1]+'/') for f in data['files']):
        return data
    counts = {}
    for f in data['files']:
        name = f.get('asset', {}).get('name') if isinstance(f.get('asset'), dict) else None
        if safe_original_name(name):
            counts[name.lower()] = counts.get(name.lower(), 0) + 1
    for f in data['files']:
        name = f.get('asset', {}).get('name') if isinstance(f.get('asset'), dict) else None
        if safe_original_name(name) and counts[name.lower()] == 1:
            f['archive_name'] = name
    validate_names(data['files'])
    return data


def expected_files(root):
    releases.verify(root)
    manifest = root / 'manifest.json'
    if manifest.stat().st_size > 8 * 1024 * 1024:
        raise ValueError('Manifest exceeds 8 MiB')
    data = json.loads(manifest.read_text(encoding='utf-8'))
    if len(data['files']) > 99 or sum(x['size'] for x in data['files']) > 512 * 1024 * 1024:
        raise ValueError('Snapshot exceeds remote archive budget')
    validate_names(data['files'])
    result = {'manifest.json': (manifest, manifest.stat().st_size, releases.digest_file(manifest))}
    for item in data['files']:
        result[stored_name(item)] = (root / item['path'], item['size'], item['sha256'])
    return data, result


def verify_remote(base, rid, expected, call=api):
    rows = call(base + '/releases/' + str(rid) + '/assets?per_page=100')
    if not isinstance(rows, list) or len(rows) != len(expected):
        raise ValueError('Remote asset count mismatch')
    seen = set()
    for row in rows:
        name = row.get('name')
        if name not in expected or name in seen:
            raise ValueError('Unexpected or duplicate remote asset')
        _, size, digest = expected[name]
        if row.get('state') != 'uploaded' or row.get('size') != size or row.get('digest') != 'sha256:' + digest:
            raise ValueError('Remote digest or size mismatch; draft is not complete')
        seen.add(name)


def publish(source, target, snapshot, tag, call=api, title=None, original_names=None):
    if not re.fullmatch(r'repovault-archive-[1-9][0-9]*-[1-9][0-9]*(?:-r[1-9][0-9]*(?:-a[1-9][0-9]*)?)?', tag):
        raise ValueError('Invalid archive tag')
    root = pathlib.Path(snapshot).resolve(strict=True)
    data, expected = expected_files(root)
    if data['source'].lower() != source:
        raise ValueError('Snapshot source mismatch')
    enabled = original_names if original_names is not None else os.environ.get('VAULT_ORIGINAL_NAMES') == 'true'
    if enabled and data['files']:
        data = with_original_names(data, tag)
        with tempfile.TemporaryDirectory(prefix='repovault-named-manifest-') as tmp:
            manifest = pathlib.Path(tmp) / 'manifest.json'
            manifest.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding='utf-8')
            if manifest.stat().st_size > 8 * 1024 * 1024:
                raise ValueError('Manifest exceeds 8 MiB')
            expected = {'manifest.json': (manifest, manifest.stat().st_size, releases.digest_file(manifest))}
            for item in data['files']:
                expected[stored_name(item)] = (root / item['path'], item['size'], item['sha256'])
            return publish_expected(source, target, data, expected, tag, call, title)
    return publish_expected(source, target, data, expected, tag, call, title)


def publish_expected(source, target, data, expected, tag, call, title):
    if not data['releases']:
        return {'state': 'no_releases', 'files': 0}
    base, repo = identity(source, target, call)
    branch = repo.get('default_branch')
    if not isinstance(branch, str) or not branch or len(branch) > 255:
        raise ValueError('Target default branch unavailable')
    commit = call(base + '/commits/' + urllib.parse.quote(branch, safe='')).get('sha')
    if not isinstance(commit, str) or not re.fullmatch(r'[0-9a-f]{40}', commit):
        raise ValueError('Target must already contain a Git backup')
    matches = call(base + '/git/matching-refs/tags/' + tag)
    if not isinstance(matches, list) or any(not isinstance(m, dict) or not isinstance(m.get('ref'), str) for m in matches):
        raise ValueError('Cannot confirm archive tag availability')
    if any(m['ref'] == 'refs/tags/' + tag for m in matches):
        raise ValueError('Archive tag already exists; refusing overwrite')
    release = call(base + '/releases', 'POST', payload={
        'tag_name': tag, 'target_commitish': commit, 'name': title[:200] if title else 'RepoVault archive ' + tag,
        'body': 'Independent backup of public Release metadata and attachments. See manifest.json.',
        'draft': True, 'prerelease': True, 'make_latest': 'false'})
    rid = release.get('id')
    if type(rid) is not int or rid <= 0 or release.get('draft') is not True or release.get('tag_name') != tag:
        raise ValueError('Draft identity not confirmed')
    for name, (file, size, digest) in expected.items():
        endpoint = 'https://uploads.github.com/' + base + '/releases/' + str(rid) + '/assets?name=' + urllib.parse.quote(name, safe='')
        asset = call(endpoint, 'POST', file=file)
        if asset.get('name') != name or asset.get('size') != size or asset.get('digest') != 'sha256:' + digest or asset.get('state') != 'uploaded':
            raise ValueError('Upload verification failed; draft retained for inspection')
    verify_remote(base, rid, expected, call)
    identity(source, target, call)
    final = call(base + '/releases/' + str(rid), 'PATCH', payload={'draft': False, 'prerelease': True, 'make_latest': 'false'})
    if final.get('id') != rid or final.get('draft') is not False or final.get('tag_name') != tag:
        raise ValueError('Publish not confirmed; inspect GitHub before retry')
    verify_remote(base, rid, expected, call)
    return {'state': 'published', 'release_id': rid, 'files': len(expected)-1,
            'url': 'https://github.com/OpenSource-Vault/' + target + '/releases/tag/' + tag}


def restore(download, destination):
    root = pathlib.Path(download).resolve(strict=True)
    raw = (root / 'manifest.json').read_bytes()
    if len(raw) > 8 * 1024 * 1024:
        raise ValueError('Manifest too large')
    manifest = json.loads(raw)
    if manifest.get('version') != 1 or not isinstance(manifest.get('files'), list) or len(manifest['files']) > 99:
        raise ValueError('Invalid snapshot')
    validate_names(manifest['files'])
    seen = set()
    for item in manifest['files']:
        name = stored_name(item)
        file = root / name
        if name in seen or file.resolve() != file or not file.is_file() or file.stat().st_size != item['size'] or releases.digest_file(file) != item['sha256']:
            raise ValueError('Missing or corrupt object')
        seen.add(name)
    dest = pathlib.Path(destination).absolute()
    dest.mkdir(parents=True, exist_ok=False)
    for item in manifest['files']:
        path = dest / item['path']
        path.parent.mkdir(parents=True, exist_ok=True)
        with path.open('xb') as out, (root / stored_name(item)).open('rb') as inp:
            shutil.copyfileobj(inp, out)
    with (dest / 'manifest.json').open('xb') as out:
        out.write(raw)
    return releases.verify(dest)


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest='command', required=True)
    b = sub.add_parser('publish')
    b.add_argument('source'); b.add_argument('target'); b.add_argument('snapshot'); b.add_argument('tag')
    v = sub.add_parser('restore')
    v.add_argument('download'); v.add_argument('destination')
    a = p.parse_args()
    print(json.dumps(publish(a.source, a.target, a.snapshot, a.tag) if a.command == 'publish' else {'verified': restore(a.download, a.destination)}))


if __name__ == '__main__':
    main()
