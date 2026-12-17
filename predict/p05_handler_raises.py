# PREDICT: which of the three tasks fail, and what is the message?
import os
import signal
import threading
import time


def h(signum, frame):
    raise RuntimeError('from handler')


signal.signal(signal.SIGUSR1, h)
threading.Timer(0.5, os.kill, (os.getpid(), signal.SIGUSR1)).start()
for i in range(3):
    try:
        time.sleep(1)
        print('task', i, 'ok')
    except Exception as e:
        print('task', i, 'failed:', e)
