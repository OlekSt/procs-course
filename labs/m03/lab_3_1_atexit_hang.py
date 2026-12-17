# Lab 3.1: the atexit hang. Run it as:   time python3 lab_3_1_atexit_hang.py
# PREDICT: how long until your shell prompt comes back? Then try --not-daemon.
import argparse
import multiprocessing as mp
import os
import signal
import sys
import time


def child(seconds):
    signal.signal(signal.SIGTERM, signal.SIG_IGN)     # like drop_signal in BaseWorker
    print('child started', os.getpid(), flush=True)
    time.sleep(seconds)


if __name__ == '__main__':
    ap = argparse.ArgumentParser()
    ap.add_argument('--sleep', type=float, default=30)
    ap.add_argument('--not-daemon', action='store_true')
    args = ap.parse_args()

    p = mp.Process(target=child, args=(args.sleep,), daemon=not args.not_daemon)
    p.start()
    time.sleep(1)
    print('parent exiting...', flush=True)
    sys.exit(0)       # atexit: terminate() is ignored by the child, then join() waits for it
