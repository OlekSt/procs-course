# Lab 5.2: re-entrancy. Two signals 0.3 s apart; the handler takes a second.
# PREDICT: what depth does the second "enter handler" line show?
import os
import signal
import threading
import time

depth = 0


def h(signum, frame):
    global depth
    depth += 1
    print('enter handler, depth', depth, flush=True)
    time.sleep(1)
    print('leave handler, depth', depth, flush=True)
    depth -= 1


signal.signal(signal.SIGUSR1, h)
threading.Timer(0.2, os.kill, (os.getpid(), signal.SIGUSR1)).start()
threading.Timer(0.5, os.kill, (os.getpid(), signal.SIGUSR1)).start()
time.sleep(2.5)
