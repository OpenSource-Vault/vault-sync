"""Local Git LFS pointer inventory and object hash verification; never fetches or uploads."""
import argparse
import hashlib
import pathlib
import re
import subprocess
import json


def parse_inventory(output):
    oids = set()
    for line in output.splitlines():
        if not line:
            continue
        m = re.fullmatch(r'([0-9a-f]{64}) [*-] .+', line)
        if not m:
            raise ValueError('Unexpected git-lfs listing; cannot guarantee completeness')
        oids.add(m.group(1))
    return sorted(oids)


def inventory(repo):
    result = subprocess.run(['git', '-C', str(repo), 'lfs', 'ls-files', '--all', '--long'],
                            check=True, text=True, stdout=subprocess.PIPE, timeout=120)
    return parse_inventory(result.stdout)


def verify_objects(oids, objects):
    root = pathlib.Path(objects).resolve(strict=True)
    missing, corrupt = [], []
    for oid in sorted(set(oids)):
        if not re.fullmatch(r'[0-9a-f]{64}', oid):
            raise ValueError('Invalid LFS object ID')
        path = root / oid[:2] / oid[2:4] / oid
        if not path.is_file():
            missing.append(oid)
            continue
        if path.resolve() != path:
            corrupt.append(oid)
            continue
        h = hashlib.sha256()
        with path.open('rb') as f:
            for chunk in iter(lambda: f.read(1024*1024), b''):
                h.update(chunk)
        if h.hexdigest() != oid:
            corrupt.append(oid)
    return {'objects': len(set(oids)), 'missing': missing, 'corrupt': corrupt}


def main():
    p = argparse.ArgumentParser()
    p.add_argument('repo')
    p.add_argument('--objects', help='Trusted local lfs/objects directory')
    a = p.parse_args()
    oids = inventory(a.repo)
    report = verify_objects(oids, a.objects) if a.objects else {'objects': len(oids), 'oids': oids, 'verified': False}
    print(json.dumps(report, indent=2))
    if a.objects and (report['missing'] or report['corrupt']):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
