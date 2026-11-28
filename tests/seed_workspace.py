"""Explicit-path synthetic browser fixture. Never fetches jobs or overwrites product data."""
import argparse
import sys
from pathlib import Path

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
from engine.company_feeds import Job
from engine.discovery import DiscoveryStore


def fixture_store(path):
    store = DiscoveryStore(path)
    profile = {
        'career_details': {'preferred_work_types': ['Hybrid', 'Onsite'], 'minimum_ctc_inr': 500000,
                           'excluded_states': ['Telangana', 'Andhra Pradesh']},
        'skills_and_experience': {'total_years_experience': 0.5, 'full_time_months': 6, 'skills': ['Python', 'RAG']},
        'education': {'graduation_year': 2025},
    }
    source = {'name': 'Synthetic test employer', 'category': 'product'}
    jobs = [Job(source=source['name'], source_kind='fixture', external_id=str(index),
                title=title, company='Fixture Software', location='Noida, India',
                description='Python and RAG. Graduate role, 0-1 years experience. Electronics or related field.',
                apply_url=f'https://example.invalid/jobs/{index}', work_mode='hybrid')
            for index, title in enumerate(['Graduate AI Engineer', 'Junior Python Engineer'], 1)]
    jobs.append(Job(source=source['name'], source_kind='fixture', external_id='unplaced',
                    title='Graduate Python Engineer', company='Fixture Software', location='India',
                    description='Python and RAG. Graduate role, 0-1 years experience. Electronics or related field.',
                    apply_url='https://example.invalid/jobs/unplaced', work_mode='hybrid'))
    store.save_source(source, jobs, profile)
    store.meta('scan', {'status': 'complete', 'completed': 1, 'total': 1, 'fetched': len(jobs), 'failed': 0,
                        'started_at': '2026-11-28T00:00:00Z', 'finished_at': '2026-11-28T00:01:00Z'})
    return store, profile


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--db', required=True)
    args = parser.parse_args()
    path = Path(args.db).resolve()
    if path.exists() or path.is_relative_to(BASE):
        parser.error('Fixture DB must be a new file outside the product checkout')
    fixture_store(path)
    print('Synthetic workspace fixture created at explicit test path')
