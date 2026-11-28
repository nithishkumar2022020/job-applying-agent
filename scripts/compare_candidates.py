import argparse
import json
import sys
from pathlib import Path

import yaml

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
from engine.discovery import DiscoveryStore, ASSESSMENT_VERSION


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--before', type=Path, required=True)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    before = json.loads(args.before.read_text())
    profile = yaml.safe_load((BASE / 'config/profile.yaml').read_text())
    snapshot = DiscoveryStore(BASE / 'data/discovery.db').snapshot(profile, include_excluded=True)
    previous = {job['id']: job for job in before['jobs']}
    current = {job['id']: job for job in snapshot['jobs'] if job['status'] != 'excluded'}
    all_records = {alias: job for job in snapshot['jobs'] for alias in [job['id'], *job.get('aliases', [])]}
    def describe(job):
        return dict(id=job['id'], company=job['company'], title=job['title'], minimum_years=job.get('minimum_years'),
                    track=job.get('match_track'), matched_skills=job.get('matched_skills'), warnings=job.get('warnings'),
                    freshness=job.get('freshness', {}).get('status'))
    added = [dict(describe(job), reason='Role-content evidence survives company/benefit removal; experience or office facts may still be unknown. This is reassessment of cached content, not a new vacancy.') for identifier, job in current.items() if identifier not in previous and not any(alias in previous for alias in job.get('aliases', []))]
    removed = [dict(id=identifier, company=job['company'], title=job['title'], reasons=all_records.get(identifier, {}).get('reasons', ['Canonical alias or inactive record; absence alone does not prove closure.'])) for identifier, job in previous.items() if identifier not in current and not any(identifier in item.get('aliases', []) for item in current.values())]
    report = dict(assessment_version=ASSESSMENT_VERSION, baseline_count=len(previous), current_count=len(current),
                  stored_active_count=snapshot['counts']['found'], added=added, removed=removed,
                  retained=sum(identifier in current or any(identifier in job.get('aliases', []) for job in current.values()) for identifier in previous),
                  note='Profile unchanged. No vacancy quota or new-verification claim. Canonical aliases counted as retained; unknown facts remain review-only.')
    args.output.write_text(json.dumps(report, indent=2, ensure_ascii=False))
    print(json.dumps({key: report[key] for key in ('baseline_count', 'current_count', 'retained')}))


if __name__ == '__main__':
    main()
