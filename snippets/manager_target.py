# Module 12: target shape of the manager (Django project code; not runnable here).
def shutdown(workers, grace):
    for p in workers:
        if p.is_alive():
            p.terminate()                                     # SIGTERM
    deadline = time.monotonic() + grace
    for p in workers:
        p.join(max(0.0, deadline - time.monotonic()))
    for p in workers:
        if p.is_alive():
            LoggerSQManager.error(f'worker {p.pid} did not stop in {grace}s, killing')
            p.kill()
            p.join()


def main():
    stop = StopFlag()                                         # from src/graceful_pool.py
    signal.signal(signal.SIGTERM, stop)
    signal.signal(signal.SIGINT, stop)
    workers = []
    try:
        while not stop.requested:
            multiprocessing.active_children()                 # reap finished workers
            workers = [p for p in workers if p.is_alive()]    # do not grow forever
            ...   # existing loop body: check stop.requested at every loop level; workers.append(worker)
            nap(sleep_between_runs, stop)                     # replaces both t_sleep calls
    except Exception as e:
        LoggerSQManager.error(f'manager crashed: {e}')
        return 1                                              # supervisors must see a crash as a crash
    finally:
        shutdown(workers, grace=SYSTEM_QUEUE_STOP_GRACE)
    return 0
