# Lab 7.1: test every case of the liveness ladder.
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2] / 'src'))
from procinfo import is_same_live_process, kill_zero, read_proc   # noqa: E402

pid = os.fork()
if pid == 0:
    time.sleep(30)
    os._exit(0)
st = read_proc(pid)[1]
print('alive, right identity :', is_same_live_process(pid, st))        # True
print('alive, wrong identity :', is_same_live_process(pid, st + 1))    # False: a recycled PID
os.kill(pid, 9)
time.sleep(0.2)
print('zombie, kill(pid, 0)  :', kill_zero(pid))                       # True: the weak check lies
print('zombie, identity check:', is_same_live_process(pid, st))        # False
os.waitpid(pid, 0)
print('gone                  :', is_same_live_process(pid, st))        # False
