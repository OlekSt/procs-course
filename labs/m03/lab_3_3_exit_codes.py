# Lab 3.3: exit codes. PREDICT the four numbers before running.
import multiprocessing as mp
import os
import signal
import sys


def killed_by_sigkill():
    os.kill(os.getpid(), signal.SIGKILL)


def raises():
    raise RuntimeError('boom')          # traceback goes to stderr, exit code 1


def exits_3():
    sys.exit(3)


def ok():
    pass


if __name__ == '__main__':
    for fn in (killed_by_sigkill, raises, exits_3, ok):
        p = mp.Process(target=fn)
        p.start()
        p.join()
        print(f'{fn.__name__:18} exitcode={p.exitcode}')
