# Lab 5.1: an exception raised in a handler is swallowed by the loop's except.
# PREDICT: which tasks run, and does the loop stop?
import os
import signal
import threading
import time


def handler(signum, frame):
    raise RuntimeError('DB error inside the handler')    # stand-in for save() failing


signal.signal(signal.SIGUSR1, handler)
threading.Timer(0.5, os.kill, (os.getpid(), signal.SIGUSR1)).start()

for task in range(1, 4):                  # stand-in for process_batch
    try:
        print('task', task, 'running', flush=True)
        time.sleep(1)                     # stand-in for process_task
        print('task', task, 'finished', flush=True)
    except Exception as e:                # stand-in for the except in process_batch
        print('task', task, 'FAILED:', e, flush=True)
print('loop ended normally: the stop request was lost')
