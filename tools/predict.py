#!/usr/bin/env python3
"""Predict-the-output trainer.

  python3 tools/predict.py --list
  python3 tools/predict.py p04        # shows the code, asks for your prediction, runs it, shows the answer
"""
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def find(name):
    matches = sorted((ROOT / 'predict').glob(f'{name}*.py'))
    if not matches:
        sys.exit(f'no exercise matches {name!r}; try --list')
    return matches[0]


def main():
    if len(sys.argv) != 2:
        sys.exit(__doc__)
    if sys.argv[1] == '--list':
        for p in sorted((ROOT / 'predict').glob('p*.py')):
            print(p.stem)
        return
    path = find(sys.argv[1])
    print(f'===== {path.name} =====')
    print(path.read_text())
    print('Write down your prediction (output, order, timing, exit status), then press Enter...')
    input()
    start = time.monotonic()
    r = subprocess.run([sys.executable, str(path)], capture_output=True, text=True)
    print('----- actual stdout -----')
    print(r.stdout, end='')
    if r.stderr:
        print('----- actual stderr -----')
        print(r.stderr, end='')
    print(f'----- exit status: {r.returncode}   wall time: {time.monotonic() - start:.1f}s -----')
    answer = ROOT / 'answers' / f'{path.stem.split("_")[0]}.md'
    print()
    print(answer.read_text() if answer.exists() else '(no written answer yet)')


if __name__ == '__main__':
    main()
