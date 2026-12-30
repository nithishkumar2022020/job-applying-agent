#!/usr/bin/env python3
"""Discovery-first CLI: no login, resume upload or automatic submission."""
import argparse
import json
from pathlib import Path
from threading import Event
import yaml
import os
from engine.discovery import DiscoveryStore, scan_sources
from engine.continuous import DiscoveryLease
from engine.alerts import AlertStore


def main():
    base = Path(__file__).resolve().parent
    parser = argparse.ArgumentParser(description="India employer-first job discovery")
    commands = parser.add_subparsers(dest="command")
    gui = commands.add_parser("gui", help="Run the local dashboard")
    gui.add_argument("--port", type=int, default=8000)
    gui.add_argument("--host", choices=["127.0.0.1", "localhost"], default="127.0.0.1")
    gui.add_argument("--no-browser", action="store_true")
    commands.add_parser("search", help="Refresh public employer listings using config/profile.yaml")
    commands.add_parser("status", help="Show discovery counts and source health")
    commands.add_parser("copilot", help="Paused until approval safety is verified")
    push_rm = commands.add_parser("push-resumemaker", help="Push shortlisted/review jobs to ResumeMaker sidecar and sync submitted status")
    push_rm.add_argument("--target", default="http://127.0.0.1:5174", help="ResumeMaker sidecar base URL")
    push_rm.add_argument("--limit", type=int, default=400, help="Maximum jobs to push")
    push_rm.add_argument("--include-excluded", action="store_true", help="Also push excluded raw jobs for ResumeMaker re-scoring")
    push_rm.add_argument("--pull-only", action="store_true", help="Only pull submitted status-map from ResumeMaker")
    service = commands.add_parser('service', help='Run or manage the lightweight macOS login service')
    service.add_argument('action', choices=['run', 'install', 'start', 'stop', 'restart', 'status', 'uninstall'])
    service.add_argument('--port', type=int, default=8011)
    credentials = commands.add_parser('credentials', help='Hidden local Gemini setup; never enables AI or prints a key')
    credentials.add_argument('action', choices=['setup', 'status', 'clear'])
    args = parser.parse_args()
    from engine.local_credentials import CredentialError, credential_status, clear_credentials, load_local_credentials, setup_credentials
    if args.command == 'credentials':
        try:
            if args.action == 'setup':
                settings = yaml.safe_load((base / 'config/settings.yaml').read_text()) or {}
                default = os.environ.get('ROLEATLAS_APPLICATION_MODEL') or os.environ.get('GEMINI_MODEL') or credential_status(base)['model'] or settings.get('ai', {}).get('gemini', {}).get('model', '')
                if default.startswith('gemini-2.0-'):
                    print('The saved Gemini 2.0 model is retired. Choose an available model ID from AI Studio; no model is changed automatically.')
                    default = ''
                result = setup_credentials(base, default)
                print(json.dumps(result, indent=2))
                print('Saved locally only. Restart an already-running backend once with: python main.py service restart. AI remains off until explicitly enabled.')
            else:
                print(json.dumps(credential_status(base) if args.action == 'status' else clear_credentials(base), indent=2))
        except CredentialError as error:
            parser.error(str(error))
        return
    load_local_credentials(base)
    if args.command == 'service':
        if args.action == 'run':
            os.environ['ROLEATLAS_BACKGROUND'] = '1'
            import uvicorn
            uvicorn.run('api.server:app', host='127.0.0.1', port=args.port, access_log=False)
        else:
            from engine.local_service import manage_service
            print(json.dumps(manage_service(args.action, base, args.port), indent=2))
    elif args.command == "gui":
        import uvicorn
        import webbrowser
        if not args.no_browser:
            webbrowser.open(f"http://{args.host}:{args.port}")
        uvicorn.run("api.server:app", host=args.host, port=args.port)
    elif args.command in ("search", "status"):
        store = DiscoveryStore(os.environ.get('ROLEATLAS_DISCOVERY_DB', base / "data/discovery.db"))
        profile = yaml.safe_load((base / "config/profile.yaml").read_text())
        if args.command == "search":
            stop = Event()
            import signal
            signal.signal(signal.SIGINT, lambda *_: stop.set())
            lease = DiscoveryLease(store.path)
            if not lease.acquire():
                parser.error('A discovery or employer research run is already active')
            try:
                alerts = AlertStore(store)
                alerts.observe(store.snapshot(profile))
                result = scan_sources(base, store, profile, stop, print)
                alerts.observe(result)
                alerts.digest()
            finally:
                lease.release()
        else:
            result = store.snapshot(profile)
        print(json.dumps(dict(counts=result["counts"], scan=result["scan"], sources=result["sources"]), indent=2))
    elif args.command == "push-resumemaker":
        from engine.resumemaker_bridge import pull_resumemaker_status_map, push_jobs_to_resumemaker
        store = DiscoveryStore(os.environ.get('ROLEATLAS_DISCOVERY_DB', base / "data/discovery.db"))
        profile_path = base / "config/profile.yaml"
        if not profile_path.exists():
            profile_path = base / "config/profile.example.yaml"
        profile = yaml.safe_load(profile_path.read_text()) or {}
        if args.pull_only:
            report = pull_resumemaker_status_map(
                store,
                target_url=args.target,
                applications_db_path=os.environ.get('ROLEATLAS_APPLICATIONS_DB', str(base / "data/applications.db")),
            )
        else:
            report = push_jobs_to_resumemaker(
                store,
                profile=profile,
                target_url=args.target,
                include_excluded=args.include_excluded,
                limit=args.limit,
            )
        print(json.dumps(report, indent=2))
    elif args.command == "copilot":
        parser.error("Autofill is paused. Search first, review details, then open the official application link.")
    else:
        parser.print_help()


if __name__ == "__main__":
    main()
