import argparse
import json
import signal
import sys
from pathlib import Path
from threading import Event

BASE = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE))
from engine.discovery import DiscoveryStore
from engine.employer_discovery import expand_coverage
from engine.continuous import DiscoveryLease


def main():
    parser = argparse.ArgumentParser(description='Discover employer-linked public career feeds. Never logs in, applies or sends email.')
    parser.add_argument('--limit', type=int, default=100)
    parser.add_argument('--employer', action='append', dest='employer_ids')
    args = parser.parse_args()
    stop = Event()
    signal.signal(signal.SIGINT, lambda *_: stop.set())
    store = DiscoveryStore(BASE / 'data/discovery.db')
    with DiscoveryLease(store.path):
        result = expand_coverage(BASE, store, stop, limit=args.limit, employer_ids=args.employer_ids, notify=lambda message: print(message, flush=True))
    print(json.dumps(result))


if __name__ == '__main__':
    main()
