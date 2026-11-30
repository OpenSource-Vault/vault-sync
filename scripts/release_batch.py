"""Sequential Release snapshots; a failed version never removes completed snapshots."""
import argparse
import json
import pathlib
import re
import tempfile
import os
import urllib.error
import releases
import remote_archive
import archive_catalog

MAX_RELEASES = 20
MAX_ALL_RELEASES = 100
MAX_TOTAL = 4 * 1024**3
PER_SNAPSHOT = 512 * 1024**2


def is_rate_limited(exc):
    return isinstance(exc, urllib.error.HTTPError) and (exc.code == 429 or (exc.code == 403 and ('rate limit' in str(exc).lower() or (exc.headers is not None and (exc.headers.get('X-RateLimit-Remaining') == '0' or exc.headers.get('Retry-After'))))))


def plan(source, selected=None, opener=releases.request):
    base = 'https://api.github.com/repos/' + source + '/releases'
    rows = []
    if selected:
        for rid in selected:
            with opener(base + '/' + str(rid)) as response:
                row = json.loads(response.read(16 * 1024**2 + 1))
            if row.get('id') != rid or row.get('draft') is True:
                raise ValueError('Selected release unavailable')
            rows.append(row)
    else:
        for row in releases.pages(base, opener):
            if row.get('draft') is True:
                continue
            rows.append(row)
            if len(rows) > MAX_ALL_RELEASES:
                raise ValueError('More than 100 releases; select groups on the release catalog')
    ids = [int(releases.asset_id(row['id'])) for row in rows]
    if len(set(ids)) != len(ids):
        raise ValueError('Duplicate upstream release ID')
    return rows


def archive_batch(source, target, run_tag, selected=None, publish=True,
                  opener=releases.request, publisher=remote_archive.publish,
                  backup=releases.backup, verify_identity=remote_archive.identity, catalog=None, selected_asset=None):
    if remote_archive.target_name(source) != target:
        raise ValueError('Target identity mismatch')
    if not re.fullmatch(r'repovault-archive-[1-9][0-9]*-[1-9][0-9]*', run_tag):
        raise ValueError('Invalid run tag')
    if selected and (len(selected) > MAX_RELEASES or len(set(selected)) != len(selected)):
        raise ValueError('Invalid selection')
    if selected_asset is not None:
        releases.asset_id(selected_asset)
        if not selected or len(selected) != 1:
            raise ValueError('Asset selection requires exactly one release')
    if publish:
        verify_identity(source, target)
    if os.environ.get('GH_TOKEN') and opener is releases.request:
        releases.verify_public(source, opener)
    rows = plan(source, selected, opener)
    results = []
    budget = MAX_TOTAL
    base = 'https://api.github.com/repos/' + source + '/releases'
    rate_limited = False
    for row in rows:
        rid = row['id']
        label = str(row.get('tag_name') or rid)[:120]
        entry = {'release_id': rid, 'tag': label, 'parts': [], 'state': 'failed'}
        results.append(entry)
        if rate_limited:
            entry['error'] = 'Deferred: GitHub API rate limit; retry remaining versions later'
            print(json.dumps(entry, ensure_ascii=False), flush=True)
            continue
        try:
            release_opener = releases.cached_metadata(opener)
            assets = list(releases.pages(base + '/' + str(rid) + '/assets', release_opener))
            if selected_asset is not None:
                assets = [a for a in assets if a.get('id') == selected_asset]
                if len(assets) != 1:
                    raise ValueError('Selected asset unavailable or duplicate')
            if len(assets) > 200:
                raise ValueError('More than 200 assets in one release; select individual files')
            asset_ids = [int(releases.asset_id(a['id'])) for a in assets]
            if len(set(asset_ids)) != len(asset_ids):
                raise ValueError('Duplicate asset ID')
            if any(type(a.get('size')) is not int or a['size'] < 0 for a in assets):
                raise ValueError('Invalid asset size')
            total = sum(a['size'] for a in assets)
            asset_map = {a['id']: a for a in assets}
            # Split when previous copies exist: only missing/changed files are uploaded.
            has_previous = catalog is not None and any(catalog.has_candidates(rid, a['id']) for a in assets)
            if selected_asset is None and not has_previous and total <= PER_SNAPSHOT and len(assets) <= 99:
                parts = [(None, total)]
            else:
                parts = [(a['id'], a['size']) for a in assets]
            for aid, size in parts:
                part = {'asset_id': aid, 'bytes': size, 'state': 'failed'}
                entry['parts'].append(part)
                if rate_limited:
                    part['error'] = 'Deferred: GitHub API rate limit'
                    continue
                if catalog is not None and aid is not None:
                    try:
                        match = catalog.match(rid, asset_map[aid])
                        if match:
                            part.update(state='reused', evidence=[match], url=match['url'], verification='upstream_sha256_and_remote_manifest')
                            continue
                    except Exception as exc:
                        part['error'] = type(exc).__name__ + ': catalog check failed'
                        if is_rate_limited(exc): rate_limited = True
                        continue
                if size > PER_SNAPSHOT or size > budget:
                    part['error'] = 'Single file or remaining run budget exceeded'
                    continue
                budget -= size
                try:
                    with tempfile.TemporaryDirectory(prefix='repovault-release-') as tmp:
                        dest = pathlib.Path(tmp) / 'snapshot'
                        data = backup(source, dest, max(1, min(PER_SNAPSHOT, budget + size)), release_opener,
                                      release_id=rid, selected_asset=aid)
                        releases.verify(dest)
                        expected = set(asset_ids) if aid is None else {aid}
                        actual = {int(item['path'].split('/')[-1]) for item in data['files']}
                        if actual != expected or sum(item['size'] for item in data['files']) != size:
                            raise ValueError('Upstream asset list changed; select again')
                        if catalog is not None and aid is not None:
                            match = catalog.match(rid, asset_map[aid], data['files'][0]['sha256'])
                            if match:
                                part.update(state='reused', evidence=[match], url=match['url'], verification='downloaded_sha256_and_remote_manifest')
                                continue
                        tag = run_tag + '-r' + str(rid) + ('-a' + str(aid) if aid is not None else '')
                        if publish:
                            saved = publisher(source, target, dest, tag, title='RepoVault · ' + label + (' · asset ' + str(aid) if aid is not None else ''))
                            if saved.get('state') != 'published':
                                raise ValueError('Snapshot not confirmed')
                            part['url'] = saved['url']
                            part['evidence'] = [{'release_id': rid, 'asset_id': int(f['path'].split('/')[-1]), 'size': f['size'], 'sha256': f['sha256'], 'archive_tag': tag, 'archive_release_id': saved.get('release_id'), 'url': saved['url']} for f in data['files']]
                        part['state'] = 'published' if publish else 'verified'
                except Exception as exc:
                    part['error'] = type(exc).__name__ + ': ' + str(exc)[:200]
                    if is_rate_limited(exc): rate_limited = True
            ok = sum(p['state'] in ('published', 'verified', 'reused') for p in entry['parts'])
            entry['state'] = 'complete' if ok == len(parts) else 'partial' if ok else 'failed'
        except Exception as exc:
            entry['error'] = type(exc).__name__ + ': ' + str(exc)[:200]
            if is_rate_limited(exc): rate_limited = True
        print(json.dumps(entry, ensure_ascii=False), flush=True)
    report = {'version': 1, 'source': source, 'releases': [{k: row.get(k) for k in ('id', 'tag_name', 'name', 'published_at')} for row in rows],
              'files': [], 'scope': {'kind': 'release_batch_index', 'selected_ids': selected, 'selected_asset': selected_asset},
              'batch_results': results, 'inventory_version': 1,
              'coverage': 'asset_bytes', 'reused_parts': sum(p['state'] == 'reused' for e in results for p in e['parts'])}
    if publish and rows:
        with tempfile.TemporaryDirectory(prefix='repovault-index-') as tmp:
            dest = pathlib.Path(tmp)
            # Standard manifest plus explicit batch outcomes; no attachment bytes in index.
            (dest / 'manifest.json').write_text(json.dumps(report, ensure_ascii=False), encoding='utf-8')
            saved = publisher(source, target, dest, run_tag, title='RepoVault · 发行归档批次索引')
            if saved.get('state') != 'published':
                raise ValueError('Batch index not confirmed')
            report['index_url'] = saved['url']
    return report


def main():
    p = argparse.ArgumentParser()
    p.add_argument('source'); p.add_argument('target'); p.add_argument('tag')
    p.add_argument('--ids', default='')
    p.add_argument('--asset-id', type=int)
    p.add_argument('--publish', action='store_true')
    a = p.parse_args()
    if a.ids and not re.fullmatch(r'[1-9][0-9]*(?:,[1-9][0-9]*)*', a.ids):
        p.error('Invalid release IDs')
    ids = [int(x) for x in a.ids.split(',')] if a.ids else None
    catalog = archive_catalog.Catalog(a.source, a.target) if a.publish else None
    report = archive_batch(a.source, a.target, a.tag, ids, a.publish, catalog=catalog, selected_asset=a.asset_id)
    result = {'index_url': report.get('index_url'), 'results': report['batch_results']}
    print(json.dumps(result, ensure_ascii=False))
    if any(r['state'] != 'complete' for r in result['results']):
        raise SystemExit(1)


if __name__ == '__main__':
    main()
