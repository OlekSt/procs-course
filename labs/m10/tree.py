# Lab 10.2: who gets the signal? A parent with one child; both log SIGTERM and carry on.
#   systemd-run --user --unit=treeA -p KillMode=control-group -p TimeoutStopSec=4 python3 /full/path/tree.py
#   systemctl --user stop treeA ; journalctl --user -u treeA
# Repeat with -p KillMode=mixed and compare which processes logged SIGTERM.
import multiprocessing as mp
import os
import signal
import time


def log_it(signum, frame):
    print(f'pid {os.getpid()} got {signal.Signals(signum).name}', flush=True)


def child():
    signal.signal(signal.SIGTERM, log_it)
    while True:
        time.sleep(1)


if __name__ == '__main__':
    signal.signal(signal.SIGTERM, log_it)
    mp.Process(target=child).start()
    while True:
        time.sleep(1)
