"""Check readiness and the exact deployed release, never just HTTP 200."""
import argparse
import json
import time
import urllib.request

parser = argparse.ArgumentParser()
parser.add_argument('url')
parser.add_argument('--version')
parser.add_argument('--attempts', type=int, default=30)
parser.add_argument('--delay', type=float, default=10)
args = parser.parse_args()
for attempt in range(1, args.attempts + 1):
    try:
        with urllib.request.urlopen(args.url.rstrip('/') + '/health', timeout=15) as response:
            payload = json.load(response)
        if payload.get('status') != 'ok':
            raise ValueError('Application reports unhealthy')
        if args.version and payload.get('version') != args.version:
            raise ValueError(f"Waiting for {args.version}; running {payload.get('version')}")
        print(json.dumps({'verified': True, 'attempt': attempt, **payload}))
        break
    except Exception as error:
        print(f'Attempt {attempt}/{args.attempts}: {error}', flush=True)
        if attempt == args.attempts:
            raise SystemExit('Deployment verification FAILED')
        time.sleep(args.delay)
