import re
import signal
import time

import pytest

from helpers import Live, run


def test_lab_1_1_copy_on_write():
    r, _ = run('labs/m01/lab_1_1_cow.py')
    assert 'x=101' in r.stdout and 'parent x=1' in r.stdout


def test_lab_1_2_shared_offset():
    r, _ = run('labs/m01/lab_1_2_offset.py')
    assert r.stdout.strip() == "'child parent'"


def test_lab_2_1_zombie():
    r, _ = run('labs/m02/lab_2_1_zombie.py')
    assert re.search(r'\sZ\S*\s', r.stdout), r.stdout
    assert 'zombie counts as alive' in r.stdout
    assert 'reaped, exit code = 7' in r.stdout
    assert 'now it is really gone' in r.stdout


def test_lab_2_2_orphan_is_reparented():
    r, _ = run('labs/m02/lab_2_2_orphan.py')
    parent = int(re.search(r'parent pid (\d+)', r.stdout).group(1))
    before = int(re.search(r'before: (\d+)', r.stdout).group(1))
    after = int(re.search(r'died: (\d+)', r.stdout).group(1))
    assert before == parent and after != parent


def test_lab_2_3_reaping():
    r, _ = run('labs/m02/lab_2_3_reaping.py')
    assert 'alive? False' in r.stdout
    first, second = r.stdout.split('alive?')
    assert re.search(r'\sZ', first) and not re.search(r'\sZ', second)


def test_lab_3_1_parent_waits_for_the_child():
    r, took = run('labs/m03/lab_3_1_atexit_hang.py', '--sleep', 3)
    assert 'parent exiting...' in r.stdout
    assert took >= 2.8                     # the parent could not leave before the child did


def test_lab_3_2_handler_inheritance():
    r, _ = run('labs/m03/lab_3_2_handler_inheritance.py')
    lines = dict(line.split(': ', 1) for line in r.stdout.splitlines())
    assert 'parent_handler' in lines['fork']
    assert 'SIG_DFL' in lines['spawn']   # repr of the default handler


def test_lab_3_3_exit_codes():
    r, _ = run('labs/m03/lab_3_3_exit_codes.py')
    codes = [int(m) for m in re.findall(r'exitcode=(-?\d+)', r.stdout)]
    assert codes == [-9, 1, 3, 0]


def test_lab_4_1_handler_then_no_handler():
    p = Live('labs/m04/lab_4_1_handle.py')
    try:
        assert p.readline().startswith('pid ')
        p.send(signal.SIGUSR1)
        assert p.readline() == 'got SIGUSR1'
        p.send(signal.SIGUSR1)
        assert p.readline() == 'got SIGUSR1'
    finally:
        p.kill()
    q = Live('labs/m04/lab_4_1_handle.py', '--no-handler')
    try:
        q.readline()
        q.send(signal.SIGUSR1)
        q.p.wait(timeout=5)
        assert q.p.returncode == -signal.SIGUSR1
    finally:
        q.kill()


def test_lab_4_2_returning_handler_does_not_wake_sleep():
    p = Live('labs/m04/lab_4_2_sleep_resumes.py', '--seconds', 3)
    p.readline()
    time.sleep(0.5)
    p.send(signal.SIGUSR1)
    out = p.read_all()
    assert 'handler ran' in out and 'sleep returned after 3s' in out


def test_lab_4_3_uncatchable():
    r, _ = run('labs/m04/lab_4_3_uncatchable.py')
    assert 'SIGKILL cannot be caught' in r.stdout and 'SIGSTOP cannot be caught' in r.stdout


def test_lab_4_4_probe():
    r, _ = run('labs/m04/lab_4_4_probe.py')
    assert r.stdout.startswith('exists (alive, OR a zombie)')
    assert 'no such process' in r.stdout


def test_lab_5_1_exception_in_handler_is_swallowed():
    r, _ = run('labs/m05/lab_5_1_swallowed.py')
    assert 'task 1 FAILED: DB error inside the handler' in r.stdout
    assert 'task 2 finished' in r.stdout and 'task 3 finished' in r.stdout
    assert 'the stop request was lost' in r.stdout


def test_lab_5_2_handler_reenters_itself():
    r, _ = run('labs/m05/lab_5_2_reentrancy.py')
    assert 'enter handler, depth 2' in r.stdout


def test_lab_5_3_flag_fix():
    r, _ = run('labs/m05/lab_5_3_flag_fix.py')
    assert 'task 1 finished' in r.stdout
    assert 'stop requested: handing back task 2 and the rest' in r.stdout
    assert 'task 2 finished' not in r.stdout


def test_lab_7_1_identity_ladder():
    r, _ = run('labs/m07/lab_7_1_identity.py')
    assert r.stdout.splitlines() == [
        'alive, right identity : True',
        'alive, wrong identity : False',
        'zombie, kill(pid, 0)  : True',
        'zombie, identity check: False',
        'gone                  : False',
    ]


def test_lab_8_1_duplicates():
    r, _ = run('labs/m08/lab_8_1_duplicates.py')
    assert r.stdout.splitlines() == [
        'crash at A: emails sent = 1',
        'crash at B: emails sent = 2',
        'crash at None: emails sent = 1',
    ]


def test_lab_9_1_shared_socket():
    r, _ = run('labs/m09/lab_9_1_shared_socket.py')
    assert "parent read: b'AAAAA'" in r.stdout and "child  read: b'BBBBB'" in r.stdout


def test_lab_11_1_sigdecode_sees_handlers():
    import subprocess
    import sys
    from helpers import ROOT
    child = subprocess.Popen([sys.executable, '-c', (
        'import signal,time;'
        'signal.signal(signal.SIGTERM, lambda *a: None);'
        'signal.signal(signal.SIGINT, signal.SIG_IGN);'
        'print(1, flush=True);time.sleep(10)')], stdout=subprocess.PIPE)
    try:
        child.stdout.readline()
        out = subprocess.run([sys.executable, str(ROOT / 'labs/m11/sigdecode.py'), str(child.pid)],
                             capture_output=True, text=True).stdout
        assert "SigCgt ['SIGTERM'" in out or "'SIGTERM'" in out.split('SigCgt')[1].split('\n')[0]
        assert "'SIGINT'" in out.split('SigIgn')[1].split('\n')[0]
    finally:
        child.kill()
        child.wait()
