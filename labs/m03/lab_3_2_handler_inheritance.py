# Lab 3.2: which SIGTERM handler does the child have under fork and under spawn?
import multiprocessing as mp
import signal


def child(method):
    print(f'{method}: child sees SIGTERM handler {signal.getsignal(signal.SIGTERM)!r}')


if __name__ == '__main__':
    def parent_handler(signum, frame):
        pass

    signal.signal(signal.SIGTERM, parent_handler)
    for method in ('fork', 'spawn'):
        p = mp.get_context(method).Process(target=child, args=(method,))
        p.start()
        p.join()
