import signal
import time

from helpers import Live, run


def test_self_restart_finishes_current_task_and_hands_back_the_rest():
    r, took = run('src/graceful_pool.py')
    out = r.stdout + r.stderr
    assert r.returncode == 0
    assert 'handing back' in out
    assert 'SIGKILL' not in out
    assert "'worker-0': 0" in out and "'worker-1': 0" in out
    assert took < 12


def test_external_sigterm_is_a_clean_stop():
    p = Live('src/graceful_pool.py', '--kill-after', 0)
    try:
        time.sleep(1.5)
        p.send(signal.SIGTERM)
        out = p.read_all(timeout=20)
        assert p.p.returncode == 0
        assert 'handing back' in out and 'SIGKILL' not in out
    finally:
        p.kill()


def test_stuck_worker_is_killed_after_the_grace_period():
    r, took = run('src/graceful_pool.py', '--stuck', '--grace', 2)
    out = r.stdout + r.stderr
    assert 'ignored stop for 2s -> SIGKILL' in out
    assert "'worker-0': -9" in out and "'worker-1': 0" in out
    assert took < 15
