"""List Flask routes that no test appears to exercise (AI_LAWS: no endpoint without a test).

Usage:
    python scripts/route_test_gaps.py            # report, exit 0
    python scripts/route_test_gaps.py --strict   # exit 1 if any gap (for CI later)

HEURISTIC, not proof: a route counts as covered when its path (with <params> and
f-string {placeholders} treated as wildcards) appears as text in any test file.
Static scan only; nothing is imported or executed. Misses dynamically built paths.
"""
import argparse
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SOURCE_ROOTS = ['app.py', 'vessel_engine', 'kotodama_admin', 'shared_backend']
SKIP_PARTS = {'tests', '__pycache__', 'routes_old.py'}
ROUTE_PATTERN = re.compile(r'@\w+\.route\(\s*[\'"]([^\'"]+)[\'"]')
PARAM_PATTERN = re.compile(r'<[^>]+>')
WILDCARD = '[^/\'"?]*'
MIN_PATH_LENGTH = 2


def iter_source_files() -> list[Path]:
    files = []
    for entry in SOURCE_ROOTS:
        path = ROOT / entry
        found = [path] if path.is_file() else sorted(path.rglob('*.py'))
        files += [f for f in found if not SKIP_PARTS & set(f.parts)]
    return files


def read_test_text() -> str:
    tests = sorted(ROOT.glob('tests/**/*.py')) + sorted(ROOT.glob('vessel_engine/modules/*/tests/*.py'))
    return '\n'.join(t.read_text(errors='replace') for t in tests)


def path_regex(route: str) -> re.Pattern:
    parts = PARAM_PATTERN.split(route)
    return re.compile(WILDCARD.join(re.escape(p) for p in parts))


def find_gaps(test_text: str) -> dict[str, list[str]]:
    gaps: dict[str, list[str]] = {}
    for source in iter_source_files():
        for route in ROUTE_PATTERN.findall(source.read_text(errors='replace')):
            if len(route) < MIN_PATH_LENGTH:
                continue
            if not path_regex(route).search(test_text):
                gaps.setdefault(str(source.relative_to(ROOT)), []).append(route)
    return gaps


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    parser.add_argument('--strict', action='store_true')
    args = parser.parse_args()
    gaps = find_gaps(read_test_text())
    total = sum(len(v) for v in gaps.values())
    for source, routes in sorted(gaps.items(), key=lambda kv: -len(kv[1])):
        print(f'{source}  ({len(routes)} untested)')
        for route in routes:
            print(f'    {route}')
    print(f'\n{total} routes with no matching test text in {len(gaps)} files')
    return 1 if (args.strict and total) else 0


if __name__ == '__main__':
    sys.exit(main())
