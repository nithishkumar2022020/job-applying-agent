import json
import sys
from pathlib import Path

import yaml

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
from engine.discovery import DiscoveryStore
from engine.employers import export_employers


def main():
    store = DiscoveryStore(BASE / 'data/discovery.db')
    profile = yaml.safe_load((BASE / 'config/profile.yaml').read_text())
    snapshot = store.snapshot(profile)
    snapshot['scan'] = {key: value for key, value in snapshot['scan'].items() if key != 'worker_pid'}
    snapshot['registry'] = json.loads((BASE / 'config/discovery_sources.json').read_text())['sources']
    path = BASE / 'web/data/jobs.json'
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(snapshot, ensure_ascii=False), encoding='utf-8')
    temporary.replace(path)
    directory = export_employers(BASE, store)
    print(json.dumps({'jobs': snapshot['counts'], 'employers': directory['counts']}))


if __name__ == '__main__':
    main()
