"""Post-deploy smoke test: is production up, on the expected commit, and are vessels styled?

Usage:
    python scripts/smoke_test.py https://kotodamaapp.com improvazilla.kotodamaapp.com bigyes.kotodamaapp.com
    python scripts/smoke_test.py https://kotodamaapp.com improvazilla.kotodamaapp.com --expect-sha $(git rev-parse HEAD)

Checks, using only the standard library and read-only GET requests:
  1. <base>/health answers 200 and (optionally) reports the expected git SHA
  2. each vessel host's /login answers 200
  3. every stylesheet and script that login page links answers 200 (catches missing-CSS 404s)
Exit code 0 = all passed, 1 = at least one failure.
"""
import argparse
import json
import re
import sys
import urllib.error
import urllib.request
from urllib.parse import urljoin

TIMEOUT_SECONDS = 20
ASSET_PATTERN = re.compile(r'(?:href|src)="([^"]+\.(?:css|js)[^"]*)"')


def fetch(url: str) -> tuple[int, str]:
    """GET a URL; return (status, body). Network errors return status 0 and the reason."""
    try:
        with urllib.request.urlopen(url, timeout=TIMEOUT_SECONDS) as resp:
            return resp.status, resp.read().decode('utf-8', 'replace')
    except urllib.error.HTTPError as exc:
        return exc.code, ''
    except (urllib.error.URLError, TimeoutError) as exc:
        return 0, str(exc)


def check_health(base: str, expect_sha: str | None) -> list[str]:
    status, body = fetch(urljoin(base, '/health'))
    if status != 200:
        return [f'{base}/health returned {status}']
    sha = json.loads(body).get('git_sha', '')
    if expect_sha and sha != expect_sha:
        return [f'{base}/health runs {sha[:7]}, expected {expect_sha[:7]}']
    return []


def check_vessel(host: str) -> list[str]:
    login_url = f'https://{host}/login'
    status, html = fetch(login_url)
    if status != 200:
        return [f'{login_url} returned {status}']
    failures = []
    for asset in sorted(set(ASSET_PATTERN.findall(html))):
        asset_url = urljoin(login_url, asset)
        if not asset_url.startswith(f'https://{host}'):
            continue
        asset_status, _ = fetch(asset_url)
        if asset_status != 200:
            failures.append(f'{asset_url} returned {asset_status}')
    return failures


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('base_url')
    parser.add_argument('vessel_hosts', nargs='*')
    parser.add_argument('--expect-sha')
    args = parser.parse_args()

    failures = check_health(args.base_url, args.expect_sha)
    for host in args.vessel_hosts:
        failures += check_vessel(host)
    for line in failures:
        print(f'FAIL  {line}')
    print('SMOKE TEST PASSED' if not failures else f'SMOKE TEST FAILED ({len(failures)})')
    return 1 if failures else 0


if __name__ == '__main__':
    sys.exit(main())
