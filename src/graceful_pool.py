#!/usr/bin/env python3
"""Reference design for cooperative shutdown (Linux, Python 3.9+).

Run it:                 python3 src/graceful_pool.py
Simulate a stuck task:  python3 src/graceful_pool.py --stuck --grace 2
Restart it yourself:    python3 src/graceful_pool.py --kill-after 0   (then send SIGTERM from a terminal)
"""
import argparse
import logging
import multiprocessing as mp
import os
import signal
import threading
import time

logging.basicConfig(level=logging.INFO, format='%(asctime)s %(processName)s[%(process)d] %(message)s')
log = logging.getLogger('pool')


class StopFlag:
    # A signal handler that does exactly one thing: remember it was asked to stop.
    requested = False

    def __call__(self, signum, frame):
        self.requested = True


def nap(seconds, flag, step=0.2):
    # Sleep up to `seconds`, but notice the flag within `step` seconds.
    end = time.monotonic() + seconds
    while not flag.requested:
        left = end - time.monotonic()
        if left <= 0:
            return
        time.sleep(min(step, left))


def send_email(task, stuck):
    # Stand-in for a non-idempotent side effect (Mailgun, SMS ...).
    time.sleep(60 if (stuck and task == 3) else 1.0)


def worker_main(batch, stuck=False):
    stop = StopFlag()
    signal.signal(signal.SIGTERM, stop)            # 1. own your signals FIRST
    signal.signal(signal.SIGINT, signal.SIG_IGN)   #    Ctrl-C hits the whole process group; the manager coordinates
    parent = os.getppid()                          #    remember who started us (Lab 6.3)
    done = []
    for i, task in enumerate(batch):
        if stop.requested or os.getppid() != parent:       # 2. checkpoint between units of work
            log.info('stop requested: handing back %d unstarted task(s) %s', len(batch) - i, batch[i:])
            break                                  #    real code: UPDATE status=NotAssigned, worker_id=NULL
        send_email(task, stuck)                    # 3. a started task always completes
        done.append(task)
        log.info('task %s done', task)
    log.info('exiting cleanly, completed=%s', done)


class Manager:
    def __init__(self, grace=10.0):
        self.stop = StopFlag()
        self.grace = grace
        self.workers = []

    def spawn(self, batch, stuck=False):
        p = mp.Process(target=worker_main, args=(batch, stuck), name=f'worker-{len(self.workers)}', daemon=True)
        p.start()
        self.workers.append(p)

    def run(self):
        signal.signal(signal.SIGTERM, self.stop)
        signal.signal(signal.SIGINT, self.stop)
        # is_alive() also reaps finished children, so no zombies pile up
        while not self.stop.requested and any(p.is_alive() for p in self.workers):
            nap(0.5, self.stop)
        self.shutdown()

    def shutdown(self):
        log.info('shutting down: asking workers to stop')
        for p in self.workers:
            if p.is_alive():
                p.terminate()                       # SIGTERM means: finish what you are doing and exit
        deadline = time.monotonic() + self.grace
        for p in self.workers:
            p.join(max(0.0, deadline - time.monotonic()))
        for p in self.workers:
            if p.is_alive():
                log.error('%s ignored stop for %.0fs -> SIGKILL', p.name, self.grace)
                p.kill()
                p.join()
        log.info('exit codes: %s', {p.name: p.exitcode for p in self.workers})


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('--grace', type=float, default=5.0, help='seconds workers get to drain')
    ap.add_argument('--kill-after', type=float, default=2.5, help='send SIGTERM to ourselves after N seconds (0 = never)')
    ap.add_argument('--stuck', action='store_true', help='task 3 of the first worker hangs for 60 s')
    args = ap.parse_args()

    m = Manager(grace=args.grace)
    m.spawn(list(range(1, 6)), stuck=args.stuck)
    m.spawn(list(range(6, 11)))
    if args.kill_after > 0:
        threading.Timer(args.kill_after, os.kill, (os.getpid(), signal.SIGTERM)).start()   # simulate a restart
    m.run()


if __name__ == '__main__':
    main()
