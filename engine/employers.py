from __future__ import annotations

import json
import re
from collections import Counter
from pathlib import Path


def source_identity(source):
    kind = source['kind']
    if kind in ('greenhouse', 'lever', 'ashby'):
        return kind + ':' + source['slug'].lower()
    if kind == 'openroles':
        target = source['target']
        try:
            from openroles.discover import parse
            board = parse(target)
            if board:
                return str(board)
        except ImportError:
            pass
        return kind + ':' + target.lower().rstrip('/')
    if kind == 'jobspy':
        return ':'.join((kind, source.get('site', ''), source.get('query', ''), source.get('location', ''))).lower()
    return ':'.join((kind, source.get('slug') or source.get('homepage') or source['name'])).lower()


def company_key(value):
    key = re.sub(r'[^a-z0-9]', '', str(value).lower())
    return {'tcs': 'tataconsultancyservices', 'boschgroup': 'bosch', 'sarvamai': 'sarvam', 'geniosai': 'geniosai'}.get(key, key)


def employer_directory(base_dir, store=None):
    raw = json.loads((Path(base_dir) / 'config/employers.json').read_text())
    sources = json.loads((Path(base_dir) / 'config/discovery_sources.json').read_text()).get('sources', [])
    checks = store.meta('sources') or {} if store else {}
    verification = store.meta('employer_verification') or {} if store else {}
    candidate_counts = Counter()
    india_counts = Counter()
    if store:
        profile_path = Path(base_dir) / 'config/profile.yaml'
        if profile_path.exists():
            import yaml
            profile = yaml.safe_load(profile_path.read_text())
        else:
            profile = None
        for job in store.snapshot(profile, include_excluded=True)['jobs']:
            company = company_key(job.get('company', ''))
            if job.get('status') != 'excluded':
                candidate_counts[company] += 1
            if job.get('states') or re.search(r'\bindia\b', job.get('location', ''), re.I):
                india_counts[company] += 1
    employers = []
    for original in raw['employers']:
        item = dict(original)
        matching = [source for source in sources if source.get('company') and company_key(source['company']) == company_key(item['name'])]
        enabled = [source for source in matching if source.get('enabled')]
        successful = [checks[source['name']] for source in enabled if checks.get(source['name'], {}).get('status') == 'ok']
        partial = [checks[source['name']] for source in enabled if checks.get(source['name'], {}).get('status') == 'partial']
        errors = [checks[source['name']] for source in enabled if checks.get(source['name'], {}).get('status') == 'error']
        research = verification.get(item['id'], {})
        item.update(research)
        item['source_names'] = [source['name'] for source in enabled]
        item['connectors'] = sorted({source['kind'] for source in enabled})
        item['coverage'] = 'live_feed' if successful else 'partial' if partial else 'source_error' if errors else 'ready' if enabled else 'manual' if matching or research else 'research'
        item['source_completeness'] = [dict(source=source['name'], **checks[source['name']].get('coverage', {})) for source in enabled if source['name'] in checks]
        item['candidate_count'] = candidate_counts[company_key(item['name'])]
        item['india_listing_count'] = india_counts[company_key(item['name'])]
        item['india_hiring_status'] = 'listings_observed' if item['india_listing_count'] else 'unconfirmed'
        item['last_checked'] = max((check['checked_at'] for check in successful + partial + errors), default=research.get('checked_at'))
        item['source_errors'] = [check['error'] for check in errors + partial if check.get('error')]
        if not item.get('career_url'):
            item['career_url'] = next((source.get('homepage') for source in matching if source.get('homepage')), None)
        employers.append(item)
    employers.sort(key=lambda item: (item['priority_tier'], item['name'].lower()))
    enabled_sources = [source for source in sources if source.get('enabled')]
    return dict(schema_version=1, scope_note=raw['scope_note'], employers=employers,
                counts=dict(total=len(employers), live_feeds=sum(checks.get(source['name'], {}).get('status') == 'ok' for source in enabled_sources),
                            live_employers=sum(item['coverage'] == 'live_feed' for item in employers),
                            partial_feeds=sum(checks.get(source['name'], {}).get('status') == 'partial' for source in enabled_sources),
                            enabled_feeds=len(enabled_sources),
                            ready=sum(source['name'] not in checks for source in enabled_sources),
                            research=sum(item['coverage'] == 'research' for item in employers),
                            manual=sum(item['coverage'] == 'manual' for item in employers),
                            source_errors=sum(checks.get(source['name'], {}).get('status') == 'error' for source in enabled_sources)),
                industries=sorted({item['industry'] for item in employers}),
                categories=dict(Counter(item['category'] for item in employers)))


def export_employers(base_dir, store=None):
    result = employer_directory(base_dir, store)
    destination = Path(base_dir) / 'web/data/employers.json'
    destination.parent.mkdir(parents=True, exist_ok=True)
    temporary = destination.with_suffix('.tmp')
    temporary.write_text(json.dumps(result, ensure_ascii=False), encoding='utf-8')
    temporary.replace(destination)
    return result
