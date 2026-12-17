# PREDICT: what is printed, and how many seconds does the sleep take?
import os
import signal
import threading
import time


def h(signum, frame):
    print('handler')


signal.signal(signal.SIGUSR1, h)
threading.Timer(0.5, os.kill, (os.getpid(), signal.SIGUSR1)).start()
t = time.monotonic()
time.sleep(2)
print('slept', round(time.monotonic() - t))
