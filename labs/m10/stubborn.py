# Lab 10.1: a process that ignores SIGTERM.
#   systemd-run --user --unit=stubborn -p TimeoutStopSec=5 python3 /full/path/stubborn.py
#   time systemctl --user stop stubborn          # about 5 seconds
#   journalctl --user -u stubborn -n 20          # find the stop timeout and the SIGKILL
import signal
import time

signal.signal(signal.SIGTERM, signal.SIG_IGN)
print('ignoring SIGTERM', flush=True)
while True:
    time.sleep(1)
