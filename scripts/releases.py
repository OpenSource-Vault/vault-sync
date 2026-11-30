"""Public GitHub release snapshots, with bounded downloads and local verification."""
import argparse
import hashlib
import json
import pathlib
import re
import urllib.parse
import urllib.request

HOSTS = {'api.github.com', 'github.com', 'release-assets.githubusercontent.com', 'objects.githubusercontent.com'}


def check_url(url):
    p = urllib.parse.urlsplit(url)
    if p.scheme != 'https' or p.hostname not in HOSTS or p.username or p.password or p.port not in (None, 443):
        raise ValueError('Untrusted download URL')


class Redirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        check_url(newurl)
        return super().redirect_request(req, fp, code, msg, headers, newurl)


def request(url):
    check_url(url)
    return urllib.request.build_opener(Redirect()).open(urllib.request.Request(url, headers={'User-Agent': 'VaultSync', 'Accept': 'application/vnd.github+json'}), timeout=30)


def pages(url, opener):
    for page in range(1, 101):
        with opener(url + '?per_page=100&page=' + str(page)) as response:
            data = json.loads(response.read(16 * 1024 * 1024 + 1))
        if not isinstance(data, list) or len(data) > 100:
            raise ValueError('Invalid API response')
        yield from data
        if len(data) < 100:
            return
    raise ValueError('Pagination limit reached')


def asset_id(value):
    if type(value) is not int or value <= 0:
        raise ValueError('Invalid numeric ID')
    return str(value)


def digest_file(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def backup(repo, destination, max_bytes, opener=request, release_id=None, selected_asset=None):
    if not re.fullmatch(r'[A-Za-z0-9_-]+/[A-Za-z0-9_.-]+', repo) or repo.split('/')[1] in ('.', '..'):
        raise ValueError('Expected OWNER/REPO')
    if max_bytes <= 0:
        raise ValueError('Invalid byte limit')
    dest = pathlib.Path(destination).absolute()
    if dest.exists() or dest.is_symlink():
        raise FileExistsError(dest)
    # Exclusive directory creation prevents accidental overwrite. A failed run has no manifest.
    dest.mkdir(parents=True, exist_ok=False)
    manifest = {'version': 1, 'source': repo, 'releases': [], 'files': []}
    if release_id is not None: asset_id(release_id)
    if selected_asset is not None:
        asset_id(selected_asset)
        if release_id is None: raise ValueError('Asset selection requires release ID')
    manifest['scope'] = {'release_id': release_id, 'asset_id': selected_asset}
    remaining = max_bytes
    base = 'https://api.github.com/repos/' + repo + '/releases'
    if release_id is not None:
        with opener(base + '/' + str(release_id)) as response:
            release = json.loads(response.read(16 * 1024 * 1024 + 1))
        if not isinstance(release, dict) or release.get('id') != release_id or release.get('draft') is True:
            raise ValueError('Selected release is not available')
        chosen = [release]
    else:
        chosen = pages(base, opener)
    found = False
    for release in chosen:
        rid = asset_id(release['id'])
        manifest['releases'].append(release)
        for asset in pages(base + '/' + rid + '/assets', opener):
            aid = asset_id(asset['id'])
            if selected_asset is not None and asset['id'] != selected_asset:
                continue
            found = True
            if len(manifest['files']) >= 99:
                raise ValueError('More than 99 assets; select a release or individual asset')
            size = asset['size']
            if type(size) is not int or size < 0 or size > remaining:
                raise ValueError('Asset exceeds remaining byte budget: ' + str(size) + ' bytes; remaining ' + str(remaining) + ' bytes. Select a smaller release or individual asset.')
            url = asset['browser_download_url']
            check_url(url)
            p = urllib.parse.urlsplit(url)
            if p.hostname != 'github.com' or not p.path.lower().startswith('/' + repo.lower() + '/releases/download/'):
                raise ValueError('Unexpected asset source')
            relative = 'assets/' + rid + '/' + aid
            target = dest / relative
            target.parent.mkdir(parents=True, exist_ok=True)
            h = hashlib.sha256()
            count = 0
            with opener(url) as response, target.open('xb') as out:
                while chunk := response.read(1024 * 1024):
                    count += len(chunk)
                    if count > size:
                        raise ValueError('Asset exceeds declared size')
                    h.update(chunk)
                    out.write(chunk)
            if count != size:
                raise ValueError('Truncated asset')
            digest = h.hexdigest()
            expected = asset.get('digest')
            if expected and expected != 'sha256:' + digest:
                raise ValueError('Upstream digest mismatch')
            remaining -= count
            manifest['files'].append({'path': relative, 'name': asset['name'], 'size': count, 'sha256': digest, 'asset': asset})
    if selected_asset is not None and not found:
        raise ValueError('Selected asset is not in selected release')
    with (dest / 'manifest.json').open('x', encoding='utf-8') as f:
        json.dump(manifest, f, ensure_ascii=False, indent=2)
    return manifest


def verify(destination):
    root = pathlib.Path(destination).resolve(strict=True)
    manifest = json.loads((root / 'manifest.json').read_text(encoding='utf-8'))
    if manifest['version'] != 1:
        raise ValueError('Unsupported manifest')
    seen = set()
    for item in manifest['files']:
        rel = item['path']
        if not re.fullmatch(r'assets/[1-9][0-9]*/[1-9][0-9]*', rel) or rel in seen:
            raise ValueError('Invalid manifest path')
        seen.add(rel)
        path = root / rel
        if not path.is_file() or path.resolve() != path or path.stat().st_size != item['size'] or digest_file(path) != item['sha256']:
            raise ValueError('Integrity check failed: ' + rel)
    return len(seen)


def main():
    parser = argparse.ArgumentParser()
    sub = parser.add_subparsers(dest='command', required=True)
    b = sub.add_parser('backup')
    b.add_argument('repo')
    b.add_argument('destination')
    b.add_argument('--max-bytes', type=int, default=512 * 1024 * 1024)
    b.add_argument('--release-id', type=int)
    b.add_argument('--asset-id', type=int)
    v = sub.add_parser('verify')
    v.add_argument('destination')
    a = parser.parse_args()
    if a.command == 'backup':
        backup(a.repo, a.destination, a.max_bytes, release_id=a.release_id, selected_asset=a.asset_id)
    print('Verified assets:', verify(a.destination))


if __name__ == '__main__':
    main()
