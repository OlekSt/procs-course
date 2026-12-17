# Lab 4.2: the sleep that does not wake up.
# Run, then after two seconds:  kill -USR1 <pid>
# PREDICT: how long does the sleep take in total?
import argparse
import os
import signal
import time

ap = argparse.ArgumentParser()
ap.add_argument('--seconds', type=float, default=10)
args = ap.parse_args()


def h(signum, frame):
    print('handler ran', flush=True)


signal.signal(signal.SIGUSR1, h)
print('pid', os.getpid(), flush=True)
t = time.monotonic()
time.sleep(args.seconds)
print(f'sleep returned after {time.monotonic() - t:.0f}s')
