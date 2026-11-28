import hashlib
import json
import sys
from collections import Counter
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
from engine.discovery import DiscoveryStore
from engine.employers import source_identity


def repair(store, registry):
    if (store.meta('scan') or {}).get('status') == 'running':
        raise RuntimeError('Wait for the active job scan before repairing source identities')
    sources = registry['sources']
    names = Counter(source['name'] for source in sources)
    unique, identities, replacements, touched = [], {}, {}, []
    for source in sources:
        identity = source_identity(source)
        old_name = source['name']
        if identity in identities:
            replacements[old_name] = identities[identity]
            continue
        source = dict(source)
        if names[old_name] > 1:
            token = source.get('slug') or source.get('target')
            source['name'] = old_name + ' [' + token + ']'
            touched.append(source)
        identities[identity] = source
        replacements.setdefault(old_name, source)
        unique.append(source)
    changed_names = {source['name'] for source in sources} - {source['name'] for source in unique}
    checks = store.meta('sources') or {}
    for name in changed_names:
        checks.pop(name, None)
    migrated = 0
    with store.connect() as connection:
        rows = connection.execute('SELECT id,source,data FROM jobs').fetchall()
        for old_id, old_source, data in rows:
            if old_source not in changed_names:
                continue
            job = json.loads(data)
            destination = None
            try:
                identity = source_identity({'kind': 'openroles', 'target': job['apply_url']})
                destination = identities.get(identity)
            except (KeyError, ValueError):
                pass
            old = dict(job, active=False, superseded_source=True)
            connection.execute('UPDATE jobs SET data=? WHERE id=?', (json.dumps(old), old_id))
            if destination:
                job['source'] = destination['name']
                job['id'] = hashlib.sha256((job['source'] + ':' + (job['external_id'] or job['apply_url'])).encode()).hexdigest()[:24]
                connection.execute('INSERT OR REPLACE INTO jobs VALUES (?,?,?)', (job['id'], job['source'], json.dumps(job)))
                migrated += 1
    store.meta('sources', checks)
    return dict(sources=unique), dict(removed_duplicates=len(sources)-len(unique), renamed_boards=len(touched), migrated_records=migrated), touched


if __name__ == '__main__':
    print('Use repair(store, registry), review the resulting registry diff, then recheck returned touched sources.')
