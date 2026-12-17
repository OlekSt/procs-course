# Lab 4.1: handle, then not handle.
# Run, then from another terminal:  kill -USR1 <pid>
# Then run with --no-handler and send it once.
import argparse
import os
import signal
import time

ap = argparse.ArgumentParser()
ap.add_argument('--no-handler', action='store_true')
args = ap.parse_args()


def on_usr1(signum, frame):
    print('got', signal.Signals(signum).name, flush=True)


if not args.no_handler:
    signal.signal(signal.SIGUSR1, on_usr1)
print('pid', os.getpid(), flush=True)
while True:
    time.sleep(1)
