"""Every predict/pNN_*.py must produce exactly what answers/pNN.expected says.

Header lines in a .expected file (optional):
  #mode: sorted        compare stdout lines as a sorted list (nondeterministic order)
  #exit: -10           expected exit status (default 0)
  #time: 2.5-8         wall time must be inside this range, in seconds
"""
import pytest

from helpers import ROOT, run

EXERCISES = sorted((ROOT / 'predict').glob('p*.py'))


def parse_expected(path):
    meta, lines = {}, []
    for raw in path.read_text().splitlines():
        if raw.startswith('#') and ':' in raw:
            k, _, v = raw[1:].partition(':')
            meta[k.strip()] = v.strip()
        else:
            lines.append(raw)
    return meta, lines


@pytest.mark.parametrize('script', EXERCISES, ids=[p.stem for p in EXERCISES])
def test_predict_exercise(script):
    expected = ROOT / 'answers' / f'{script.stem.split("_")[0]}.expected'
    assert expected.exists(), f'missing {expected.name}'
    meta, want = parse_expected(expected)
    r, took = run(f'predict/{script.name}')
    got = r.stdout.splitlines()
    if meta.get('mode') == 'sorted':
        got, want = sorted(got), sorted(want)
    assert got == want
    assert r.returncode == int(meta.get('exit', 0))
    if 'time' in meta:
        lo, hi = (float(x) for x in meta['time'].split('-'))
        assert lo <= took <= hi, f'took {took:.1f}s, expected {lo}-{hi}s'


def test_every_exercise_has_a_written_answer():
    for script in EXERCISES:
        assert (ROOT / 'answers' / f'{script.stem.split("_")[0]}.md').exists(), script.name
