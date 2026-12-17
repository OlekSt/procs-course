# PREDICT: what list is printed?
import multiprocessing as mp
import os
import signal
import sys
import time


def a():
    sys.exit(3)


def b():
    raise RuntimeError('boom')


def c():
    os.kill(os.getpid(), signal.SIGTERM)
    time.sleep(5)


def d():
    pass


if __name__ == '__main__':
    procs = [mp.Process(target=f) for f in (a, b, c, d)]
    for p in procs:
        p.start()
    for p in procs:
        p.join()
    print([p.exitcode for p in procs])
