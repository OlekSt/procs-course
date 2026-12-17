# Lab 2.1: make a zombie.
# PREDICT: what is STAT in the ps output, and does kill(pid, 0) raise?
import os
import subprocess
import time

pid = os.fork()
if pid == 0:
    os._exit(7)
time.sleep(0.5)
print(subprocess.check_output(['ps', '-o', 'pid,ppid,stat,cmd', '-p', str(pid)], text=True))   # STAT = Z
os.kill(pid, 0)
print('kill(pid, 0) succeeded: the zombie counts as alive')
_, status = os.waitpid(pid, 0)
print('reaped, exit code =', os.waitstatus_to_exitcode(status))   # 7
try:
    os.kill(pid, 0)
except ProcessLookupError:
    print('now it is really gone')
