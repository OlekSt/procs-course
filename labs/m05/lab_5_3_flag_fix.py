# Lab 5.3: the fix. The handler only sets a flag; the loop acts on it at a checkpoint.
import os
import signal
import threading
import time

stop = False


def handler(signum, frame):
    global stop
    stop = True                          # the only thing the handler does


signal.signal(signal.SIGUSR1, handler)
threading.Timer(0.5, os.kill, (os.getpid(), signal.SIGUSR1)).start()

for task in range(1, 4):
    if stop:                             # checkpoint, in normal context
        print('stop requested: handing back task', task, 'and the rest')
        break
    time.sleep(1)                        # the task runs to completion
    print('task', task, 'finished')
