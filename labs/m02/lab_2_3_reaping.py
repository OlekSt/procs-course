# Lab 2.3: who reaps finished children in Python's multiprocessing?
import multiprocessing as mp
import subprocess
import time


def quick():
    pass


if __name__ == '__main__':
    p = mp.Process(target=quick)
    p.start()
    time.sleep(0.5)

    def show():
        subprocess.run(['ps', '-o', 'pid,stat,cmd', '-p', str(p.pid)])

    show()                              # STAT Z: finished but not reaped
    print('alive?', p.is_alive())       # is_alive() polls and reaps
    show()                              # gone: only the header prints
