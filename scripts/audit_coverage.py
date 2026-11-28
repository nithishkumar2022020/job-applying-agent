import argparse
import json
import re
import sys
from datetime import datetime, timezone
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
from engine.discovery import DiscoveryStore
from engine.employers import company_key
from engine.employer_discovery import expand_coverage


def select_targets(base, store):
    employers = json.loads((base / 'config/employers.json').read_text())['employers']
    sources = json.loads((base / 'config/discovery_sources.json').read_text())['sources']
    checks = store.meta('sources') or {}
    live = {company_key(source.get('company', '')) for source in sources if source.get('enabled') and checks.get(source['name'], {}).get('status') in ('ok', 'partial') and source.get('coverage_scope') != 'position_watchlist'}
    gaps = sorted((item for item in employers if company_key(item['name']) not in live), key=lambda item: (item['priority_tier'], item['name']))
    established = [item for item in gaps if item['category'] in ('mnc', 'product')][:10]
    selected = {item['id'] for item in established}
    aligned = [item for item in gaps if item['id'] not in selected and re.search(r'\bai\b|artificial|machine learning|\bdata\b|analytics|genai', item['name'] + ' ' + item['industry'], re.I)][:10]
    return [('mnc_product', item) for item in established] + [('ai_stack', item) for item in aligned]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--dry-run', action='store_true')
    args = parser.parse_args()
    store = DiscoveryStore(BASE / 'data/discovery.db')
    targets = select_targets(BASE, store)
    if len(targets) != 20:
        raise ValueError('Expected ten established and ten AI/stack coverage gaps')
    print(json.dumps([dict(group=group, id=item['id'], name=item['name']) for group, item in targets]), flush=True)
    if args.dry_run:
        return
    expand_coverage(BASE, store, limit=20, employer_ids=[item['id'] for _, item in targets], notify=lambda message: print(message, flush=True))
    verification = store.meta('employer_verification') or {}
    sources = json.loads((BASE / 'config/discovery_sources.json').read_text())['sources']
    checks = store.meta('sources') or {}
    report = dict(checked_at=datetime.now(timezone.utc).isoformat(), scope='20 employer coverage-gap audit; not a claim of current vacancies',
                  targets=[dict(group=group, employer=item['name'], employer_id=item['id'], homepage=item['homepage'],
                                source_checks=[dict(name=source['name'], target=source.get('target') or source.get('slug'), status=checks.get(source['name'], {}).get('status', 'not_checked'), error=checks.get(source['name'], {}).get('error')) for source in sources if company_key(source.get('company', '')) == company_key(item['name'])],
                                **verification.get(item['id'], {})) for group, item in targets])
    (BASE / 'docs/discovery-coverage-audit.json').write_text(json.dumps(report, indent=2, ensure_ascii=False))
    print('Saved docs/discovery-coverage-audit.json', flush=True)


if __name__ == '__main__':
    main()
