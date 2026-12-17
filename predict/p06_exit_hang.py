# PREDICT: how long does the whole script take to finish, and why?
import multiprocessing as mp
import signal
import sys
import time


def child():
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    time.sleep(3)


if __name__ == '__main__':
    mp.Process(target=child, daemon=True).start()
    time.sleep(0.5)
    print('parent exiting', flush=True)
    sys.exit(0)
