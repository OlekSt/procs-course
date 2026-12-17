# Module 12: target shape of BaseWorker (Django project code; not runnable here).
class BaseWorker(ABC, Process):
    def before_start(self):
        # 1. FIRST: own the signals. Nothing slow may run before this.
        self._stop_requested = False
        signal.signal(signal.SIGTERM, self._request_stop)
        signal.signal(signal.SIGUSR1, self._request_stop)    # keep while old managers still send it
        signal.signal(signal.SIGINT, signal.SIG_IGN)
        # 2. Only now the slow work
        dj_setup()

    def _request_stop(self, signum, frame):
        self._stop_requested = True                           # nothing else, ever

    def _nap(self, seconds, step=0.2):
        end = time.monotonic() + seconds
        while not self._stop_requested:
            left = end - time.monotonic()
            if left <= 0:
                return
            time.sleep(min(step, left))

    def _hand_back_unstarted(self):
        ids = [t.id for t in self.current_batch]
        SystemQueue.objects.filter(id__in=ids).update(
            status=TaskStatus.NotAssigned, worker_id=None, date_started=None)
        self.current_batch.clear()
        LoggerWorker.info(f'Stop requested: handed back {len(ids)} unstarted task(s)')

    def process_batch(self):
        idx = 0
        while self.current_batch:
            if self._stop_requested:                          # checkpoint between units of work
                self._hand_back_unstarted()
                return
            self.current_task = self.current_batch.pop(0)
            ...                                               # existing body; t_sleep(...) becomes self._nap(...)
            # in the finally block, after the final save: self.current_task = None
