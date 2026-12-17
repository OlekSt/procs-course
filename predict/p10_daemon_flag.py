# PREDICT: which lines print? Then change daemon=True to daemon=False and predict again.
import multiprocessing as mp
import time


def child():
    time.sleep(1)
    print('child finished', flush=True)


if __name__ == '__main__':
    p = mp.Process(target=child, daemon=True)
    p.start()
    print('parent done', flush=True)
