# Lab 2.2: make an orphan.
# The second line of the child prints AFTER the parent has died.
import os
import time

print('parent pid', os.getpid(), flush=True)
if os.fork() == 0:
    print('child ppid before:', os.getppid(), flush=True)
    time.sleep(1.5)
    print('child ppid after parent died:', os.getppid(), flush=True)   # 1, or a subreaper
    os._exit(0)
time.sleep(0.5)
os._exit(0)                       # the parent dies first
