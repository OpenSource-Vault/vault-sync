"""Local content-addressed release archive; never prune existing objects."""
import argparse
import hashlib
import json
import pathlib
import re
import shutil
import tempfile
import os


def digest(path):
    h = hashlib.sha256()
    with path.open('rb') as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b''):
            h.update(chunk)
    return h.hexdigest()


def entries(manifest):
    if manifest['version'] != 1 or not isinstance(manifest['files'], list):
        raise ValueError('Unsupported manifest')
    seen = set()
    for item in manifest['files']:
        rel, sha, size = item['path'], item['sha256'], item['size']
        if not re.fullmatch(r'assets/[1-9][0-9]*/[1-9][0-9]*', rel) or rel in seen:
            raise ValueError('Invalid asset path')
        if not re.fullmatch(r'[0-9a-f]{64}', sha) or type(size) is not int or size < 0:
            raise ValueError('Invalid asset metadata')
        seen.add(rel)
        yield rel, sha, size


def verify_file(path, sha, size):
    if not path.is_file() or path.resolve() != path or path.stat().st_size != size or digest(path) != sha:
        raise ValueError('Invalid or corrupted object: ' + str(path))


def install(source, target, sha, size):
    target.parent.mkdir(parents=True, exist_ok=True)
    if target.exists() or target.is_symlink():
        verify_file(target, sha, size)
        return
    fd, name = tempfile.mkstemp(dir=target.parent)
    os.close(fd)
    temp = pathlib.Path(name)
    try:
        shutil.copyfile(source, temp)
        verify_file(temp, sha, size)
        try:
            os.link(temp, target)
        except FileExistsError:
            verify_file(target, sha, size)
    finally:
        temp.unlink()


def manifest_path(root, name):
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]{0,127}', name):
        raise ValueError('Invalid snapshot name')
    return root / 'snapshots' / (name + '.json')


def ingest(snapshot, archive, name):
    source = pathlib.Path(snapshot).resolve(strict=True)
    root = pathlib.Path(archive).resolve()
    target = manifest_path(root, name)
    if target.exists() or target.is_symlink():
        raise FileExistsError(target)
    raw = (source / 'manifest.json').read_bytes()
    manifest = json.loads(raw)
    items = list(entries(manifest))
    for rel, sha, size in items:
        verify_file(source / rel, sha, size)
        install(source / rel, root / 'objects' / sha[:2] / sha, sha, size)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=target.parent)
    try:
        with os.fdopen(fd, 'wb') as f:
            f.write(raw)
        os.link(tmp, target)
    finally:
        os.unlink(tmp)
    return len(items)


def restore(archive, name, destination):
    root = pathlib.Path(archive).resolve(strict=True)
    raw = manifest_path(root, name).read_bytes()
    items = list(entries(json.loads(raw)))
    for rel, sha, size in items:
        verify_file(root / 'objects' / sha[:2] / sha, sha, size)
    dest = pathlib.Path(destination).absolute()
    dest.mkdir(parents=True, exist_ok=False)
    dest = dest.resolve(strict=True)
    for rel, sha, size in items:
        install(root / 'objects' / sha[:2] / sha, dest / rel, sha, size)
    with (dest / 'manifest.json').open('xb') as f:
        f.write(raw)
    return len(items)


def main():
    p = argparse.ArgumentParser()
    sub = p.add_subparsers(dest='command', required=True)
    a = sub.add_parser('ingest')
    a.add_argument('snapshot'); a.add_argument('archive'); a.add_argument('name')
    b = sub.add_parser('restore')
    b.add_argument('archive'); b.add_argument('name'); b.add_argument('destination')
    args = p.parse_args()
    count = ingest(args.snapshot, args.archive, args.name) if args.command == 'ingest' else restore(args.archive, args.name, args.destination)
    print('Verified assets:', count)


if __name__ == '__main__':
    main()
