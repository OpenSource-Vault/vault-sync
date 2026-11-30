"""Verified local Git LFS object archive; no network or billing changes."""
import argparse
import json
import pathlib
import re
from archive import install, verify_file
from lfs_inventory import inventory, verify_objects


def object_path(root, oid):
    if not isinstance(oid, str) or not re.fullmatch(r'[0-9a-f]{64}', oid):
        raise ValueError('Invalid LFS OID')
    return root / oid[:2] / oid[2:4] / oid


def archive_objects(oids, objects, destination, max_bytes=512*1024*1024):
    root = pathlib.Path(objects).resolve(strict=True)
    oids = sorted(set(oids))
    if len(oids) > 10000 or type(max_bytes) is not int or max_bytes < 0:
        raise ValueError('Invalid archive budget')
    items = []
    total = 0
    for oid in oids:
        path = object_path(root, oid)
        if not path.is_file() or path.resolve() != path:
            raise ValueError('Missing LFS object: ' + oid)
        size = path.stat().st_size
        total += size
        if total > max_bytes:
            raise ValueError('LFS archive exceeds budget')
        items.append({'oid': oid, 'size': size})
    for item in items:
        verify_file(object_path(root,item['oid']),item['oid'],item['size'])
    dest = pathlib.Path(destination).absolute()
    dest.mkdir(parents=True, exist_ok=False)
    dest = dest.resolve(strict=True)
    for item in items:
        oid, size = item['oid'], item['size']
        install(object_path(root,oid),object_path(dest/'objects',oid),oid,size)
    with (dest/'lfs-manifest.json').open('x',encoding='utf-8') as f:
        json.dump({'version':1,'objects':items},f,indent=2)
    return {'objects':len(items),'bytes':total}


def restore(source,destination):
    root=pathlib.Path(source).resolve(strict=True)
    manifest=root/'lfs-manifest.json'
    if manifest.stat().st_size>2*1024*1024:
        raise ValueError('Manifest too large')
    data=json.loads(manifest.read_text(encoding='utf-8'))
    if data.get('version')!=1 or not isinstance(data.get('objects'),list) or len(data['objects'])>10000:
        raise ValueError('Invalid LFS manifest')
    seen=set()
    for item in data['objects']:
        oid,size=item['oid'],item['size']
        if type(size) is not int or size<0 or oid in seen:
            raise ValueError('Invalid LFS object metadata')
        verify_file(object_path(root/'objects',oid),oid,size)
        seen.add(oid)
    dest=pathlib.Path(destination).absolute()
    dest.mkdir(parents=True,exist_ok=False)
    dest=dest.resolve(strict=True)
    for item in data['objects']:
        oid,size=item['oid'],item['size']
        install(object_path(root/'objects',oid),object_path(dest,oid),oid,size)
    return {'objects':len(seen),'bytes':sum(x['size'] for x in data['objects'])}


def main():
    p=argparse.ArgumentParser()
    sub=p.add_subparsers(dest='command',required=True)
    a=sub.add_parser('backup')
    a.add_argument('repo');a.add_argument('objects');a.add_argument('destination')
    a.add_argument('--max-bytes',type=int,default=512*1024*1024)
    b=sub.add_parser('restore')
    b.add_argument('archive');b.add_argument('destination')
    args=p.parse_args()
    result=archive_objects(inventory(args.repo),args.objects,args.destination,args.max_bytes) if args.command=='backup' else restore(args.archive,args.destination)
    print(json.dumps(result))


if __name__=='__main__':
    main()
