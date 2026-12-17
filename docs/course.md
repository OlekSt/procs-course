# Processes, Signals and Workers: A Deep-Dive Course

*A mentor's field guide. Case study: the system\_queue manager and its workers.*

## How to use this course

This is a lab course. Every module has a concept, a mental model, runnable code, an exercise and check-yourself questions (answers are in the Answer Key at the end). Reading about processes teaches little; watching them die on your own machine teaches a lot.

- **Environment:** Linux (your Fedora laptop is ideal), Python 3.9+, a terminal with `ps`, `pstree`, `strace`. Make a scratch folder, for example `~/lab/procs`, and save each snippet as its own file.
- **Rhythm:** read the concept, predict what each snippet prints, run it, compare. A wrong prediction is the most valuable moment in the course.
- **Goal:** by the end you can (1) explain every finding in our review of the manager and worker code, (2) build a worker pool that restarts cleanly, (3) debug a shutdown problem on a testing server.

## The case study on one page

The architecture, in six lines:

- The **manager** is a daemon loop: sweep dead workers, find tasks, split them into batches, start one worker process per batch.
- A **worker** is a `multiprocessing.Process` subclass with `daemon=True`. It receives its batch in memory, marks tasks Assigned/Running, performs side effects (Mailgun, Sloneek, SMS) and records the result.
- **Postgres is the source of truth:** `status`, `worker_id` (an OS PID) and `retry_count` per task.
- A **restart** means: the manager gets SIGTERM, tells workers to stop, exits; a new manager starts; the sweep repairs whatever is left.

This whole course is about making that last sentence true under every failure. Here are the findings from our review, and where you will learn the theory behind each:

| # | Finding | Module |
| --- | --- | --- |
| 1 | The worker's SIGUSR1 handler aborts the current task instead of letting it finish | 5, 6 |
| 2 | Exceptions raised inside the handler are swallowed by `except Exception`, so the worker keeps running | 5 |
| 3 | Handlers are installed after slow init; the child briefly runs the manager's inherited handler | 3, 4 |
| 4 | Manager exit means atexit `terminate()` then `join()` with no timeout | 3, 6 |
| 5 | `tear_down` catches only `ProcessLookupError`; one stale PID aborts the signal loop | 4, 7 |
| 6 | Zombies pass `os.kill(pid, 0)` | 2, 7 |
| 7 | PID recycling, and PIDs are only meaningful per host | 7 |
| 8 | Every restart burns a retry; non-idempotent sends get duplicated | 8 |
| 9 | DB work inside signal handlers; connections shared across fork | 5, 9 |
| 10 | systemd's kill behaviour decides what really happens at restart | 10 |

## Module 1: What a process is

**Concept.** A process is a running instance of a program. The kernel tracks, per process: a PID, a parent PID (PPID), a private virtual address space, a table of open file descriptors, signal dispositions (default / ignore / handler), environment, working directory and user id. A thread is an execution path *inside* a process; all threads share that state.

`fork()` creates a near-identical copy of the calling process. Memory is copy-on-write, so it is cheap. The child gets its own copy of the fd table, but each entry points at the **same open file description** as the parent's, which means a shared read/write offset and the same underlying socket. The child also inherits signal handlers. `fork()` returns the child's PID in the parent and 0 in the child.

`exec()` replaces the program image in the current process. Caught signal handlers are reset to default (ignored signals stay ignored); open fds survive unless marked close-on-exec.

**Mental model:** fork duplicates the *references*, not the *resources*. Two processes now hold the same file, socket or database connection. This single sentence explains half the bugs in this course.

**Lab 1.1: copy-on-write.** Predict the output before running.

```python
import os
print(f'parent pid={os.getpid()} ppid={os.getppid()}')
x = 1
pid = os.fork()
if pid == 0:                      # child
    x += 100                      # the child changes ITS copy
    print(f'child  pid={os.getpid()} ppid={os.getppid()} x={x}')
    os._exit(0)                   # not sys.exit, see note
os.waitpid(pid, 0)
print(f'parent x={x}')            # still 1
```

*Why `os._exit` and not `sys.exit`?* `sys.exit` raises `SystemExit`, which unwinds the frames the child copied from the parent, runs `atexit` handlers and flushes inherited buffers, so work gets done twice. `os._exit` leaves immediately. `multiprocessing` does the right thing for you internally; with raw `os.fork` you must do it yourself.

**Lab 1.2: shared file offset.**

```python
import os
fd = os.open('/tmp/shared.txt', os.O_RDWR | os.O_CREAT | os.O_TRUNC)
pid = os.fork()
if pid == 0:
    os.write(fd, b'child ')
    os._exit(0)
os.waitpid(pid, 0)
os.write(fd, b'parent')
print(open('/tmp/shared.txt').read())   # 'child parent': one offset, not two files
```

Now replace the file with a database socket and you understand why you call `connections.close_all()` before forking a worker (Module 9).

**Lab 1.3: look at a live process.** Run a script that sleeps, then in another terminal run `ps -o pid,ppid,pgid,stat,etime,cmd -p PID`, `pstree -ps PID`, and `ls -l /proc/PID/fd`. Find the PPID, the process group and the open files.

**Check yourself:** Q1.1 After `fork()`, does a variable change in the child affect the parent? Q1.2 Why do the parent and child share a file offset?

## Module 2: Process lifecycle: exit, wait, zombies, orphans

**Concept.** When a process ends it leaves an *exit status*: either an exit code or the number of the signal that killed it. The parent collects it with `wait()`/`waitpid()`. Until it does, the dead child remains in the process table as a **zombie** (shown as `Z` or `<defunct>` in `ps`). A zombie owns no memory, but it still owns its PID, and it still *exists* as far as `kill(pid, 0)` is concerned.

If the **parent dies first**, its children become **orphans** and are adopted by PID 1 (or a nearest subreaper such as `systemd --user`), which reaps them when they finish.

**Lab 2.1: make a zombie.**

```python
import os, subprocess, time
pid = os.fork()
if pid == 0:
    os._exit(7)
time.sleep(0.5)
print(subprocess.check_output(['ps', '-o', 'pid,ppid,stat,cmd', '-p', str(pid)], text=True))   # STAT = Z
os.kill(pid, 0)
print('kill(pid, 0) succeeded: the zombie counts as alive')
_, status = os.waitpid(pid, 0)
print('reaped, exit code =', os.waitstatus_to_exitcode(status))   # 7
try:
    os.kill(pid, 0)
except ProcessLookupError:
    print('now it is really gone')
```

**Lab 2.2: make an orphan.**

```python
import os, time
if os.fork() == 0:
    print('child ppid before:', os.getppid())
    time.sleep(1.5)
    print('child ppid after parent died:', os.getppid())   # 1, or a subreaper
    os._exit(0)
time.sleep(0.5)
os._exit(0)                      # parent dies first
```

The second line prints after your shell prompt returns. That is the point: the child outlived its parent.

**Lab 2.3: who reaps in Python?** `multiprocessing` reaps finished children only when you call `Process.start()`, `is_alive()`, `join()` or `multiprocessing.active_children()`.

```python
import multiprocessing as mp, subprocess, time

def quick():
    pass

if __name__ == '__main__':
    p = mp.Process(target=quick)
    p.start()
    time.sleep(0.5)
    show = lambda: subprocess.run(['ps', '-o', 'pid,stat,cmd', '-p', str(p.pid)])
    show()                          # STAT Z: finished but not reaped
    print('alive?', p.is_alive())   # polls and reaps
    show()                          # gone: only the header prints
```

**Relevance to your code:** a worker that crashes (OOM kill, segfault) stays a zombie until the manager calls one of those functions. `is_pid_running` (built on `os.kill(pid, 0)`) says True for it, so `sweep_dead_workers` leaves its tasks assigned. A manager that is idle never spawns, so it never reaps. One line at the top of the main loop fixes it: `multiprocessing.active_children()`.

**Check yourself:** Q2.1 What does a zombie consume? Q2.2 Which kernel entity adopts orphans? Q2.3 Why can a crashed worker block the sweep?

## Module 3: multiprocessing.Process in depth

**Start methods.** `fork` copies the parent (default on Linux up to Python 3.13), `spawn` starts a fresh interpreter and pickles the Process object, `forkserver` forks from a clean helper process (default on Linux from Python 3.14). Check yours: `python -c 'import multiprocessing as m; print(m.get_start_method())'`.

Your `BaseWorker` relies on **fork semantics**: state is set before `start()` (`set_next_batch`) and the child inherits everything. Under `spawn` or `forkserver` the object must be picklable and signal handlers are *not* inherited. If you upgrade Python, pin the method explicitly with `mp.get_context('fork')` or redesign to pass plain data (task ids) instead of ORM objects. Also note that forking a process that has threads is risky (Python 3.12+ warns about it).

**What `daemon=True` really means.** It is **not** Unix daemonization and it does not detach the worker from the manager (the comment in `BaseWorker` says it does, which is misleading). It means: *terminate this child when the parent exits normally*. The mechanism is an `atexit` hook, `multiprocessing.util._exit_function`, which runs at normal interpreter shutdown:

1. For every daemonic child: `terminate()`, which sends **SIGTERM**.
2. For every child: `join()` with **no timeout**.

Consequences: a child that ignores or slowly handles SIGTERM makes the parent hang at exit. And if the parent dies by a signal's default action (SIGKILL, or an unhandled SIGTERM) or `os._exit`, the hook never runs and the children keep running as orphans.

Other API you need: `p.terminate()` (SIGTERM), `p.kill()` (SIGKILL, 3.7+), `p.join(timeout)`, `p.exitcode` (negative number means killed by that signal, so -9 is SIGKILL), `p.sentinel`.

**Lab 3.1: the hang.** Predict how long the parent takes to exit.

```python
import multiprocessing as mp, os, signal, sys, time

def child():
    signal.signal(signal.SIGTERM, signal.SIG_IGN)     # like drop_signal in BaseWorker
    print('child started', os.getpid(), flush=True)
    time.sleep(30)

if __name__ == '__main__':
    p = mp.Process(target=child, daemon=True)
    p.start()
    time.sleep(1)
    print('parent exiting...', flush=True)
    t = time.monotonic()
    sys.exit(0)        # atexit: terminate() is ignored, then join() waits ~30 s
```

Watch it from another terminal with `pstree -p`. Then change `daemon=True` to `False`: what changes, and what does that tell you about who is doing the waiting?

**Lab 3.2: handler inheritance.**

```python
import multiprocessing as mp, signal

def child():
    print('child sees SIGTERM handler:', signal.getsignal(signal.SIGTERM))

if __name__ == '__main__':
    def parent_handler(signum, frame):
        pass
    signal.signal(signal.SIGTERM, parent_handler)
    for method in ('fork', 'spawn'):
        p = mp.get_context(method).Process(target=child)
        p.start(); p.join()
```

Under `fork` the child prints the parent's function; under `spawn` it prints the default. This is why `BaseWorker.before_start` needs `drop_signal`: the worker really does inherit the manager's `tear_down`, and in the window before `before_start` has run (it calls `dj_setup()` first) a SIGTERM would run the manager's shutdown logic *inside the worker*.

**Lab 3.3: exit codes.** Start a worker that does `os.kill(os.getpid(), signal.SIGKILL)`, another that raises an exception, another that calls `sys.exit(3)`. Print `p.exitcode` for each and match them to what you see.

**Check yourself:** Q3.1 What does `daemon=True` do? Q3.2 Why can the manager hang during exit? Q3.3 What does `exitcode == -15` mean?

## Module 4: Signals

**Concept.** A signal is an asynchronous notification delivered to a process by the kernel or by another process. For each signal a process has a *disposition*: the default action, ignore, or run a handler. Dispositions are inherited across `fork` and (for handlers) reset by `exec`.

| Signal | No. | Default action | Catchable? | Convention |
| --- | --- | --- | --- | --- |
| SIGTERM | 15 | terminate | yes | polite request to stop; sent by `kill`, systemd, `docker stop`, `Process.terminate()` |
| SIGINT | 2 | terminate | yes | Ctrl-C; goes to the **whole foreground process group** |
| SIGHUP | 1 | terminate | yes | terminal closed; many daemons use it for reload |
| SIGKILL | 9 | terminate | **no** | the kernel removes the process: no handler, no cleanup, no `finally` |
| SIGSTOP | 19 | stop | **no** | freeze; SIGCONT resumes |
| SIGUSR1 / SIGUSR2 | 10 / 12 | terminate | yes | meaning chosen by the application |
| SIGCHLD | 17 | ignore | yes | a child changed state |

The important line is SIGUSR1: it is user-defined, but if nobody installs a handler its default action is to **kill the process**. A process that has not (yet) installed its handler turns your graceful signal into a hard kill.

**Python specifics you must know.**

- `signal.signal` works only in the main thread. Python-level handlers also *run* in the main thread, between bytecodes, never in the middle of a C instruction.
- If the main thread is blocked in a system call, the call is interrupted, Python runs your handler, and (since Python 3.5, PEP 475) the call is **resumed** unless your handler raised an exception.
- A signal sent to the process may be delivered by the OS to any thread; the main thread notices at its next bytecode boundary. A long uninterrupted C call delays the handler.
- `os.kill(pid, sig)` raises `ProcessLookupError` (no such process) or `PermissionError` (exists, not yours). Signal 0 delivers nothing and only performs those checks.

**Lab 4.1: handle, then not handle.**

```python
import os, signal, time

def on_usr1(signum, frame):
    print('got', signal.Signals(signum).name, flush=True)

signal.signal(signal.SIGUSR1, on_usr1)
print('pid', os.getpid(), flush=True)
while True:
    time.sleep(1)
```

From another terminal run `kill -USR1 PID` several times. Then delete the `signal.signal` line, run again and send it once. Your shell reports `User defined signal 1` and the process is gone. That is finding 3 in one experiment.

**Lab 4.2: the sleep that does not wake up.** Predict, then send `kill -USR1 PID` after two seconds.

```python
import signal, time

def h(signum, frame):
    print('handler ran', flush=True)

signal.signal(signal.SIGUSR1, h)
t = time.monotonic()
time.sleep(10)
print(f'sleep returned after {time.monotonic() - t:.1f}s')   # about 10 s, not 2
```

A handler that returns does not wake a sleeping loop. A handler that *raises* does, and that is exactly what makes exceptions in handlers dangerous (Module 5).

**Lab 4.3: what cannot be caught.**

```python
import signal
for s in (signal.SIGKILL, signal.SIGSTOP):
    try:
        signal.signal(s, lambda *a: None)
    except OSError as e:
        print(s.name, 'cannot be caught:', e)
```

**Lab 4.4: what `os.kill(pid, 0)` really tells you.**

```python
import os

def probe(pid):
    try:
        os.kill(pid, 0)
        return 'exists (alive, OR a zombie)'
    except ProcessLookupError:
        return 'no such process'
    except PermissionError:
        return 'exists but belongs to another user'

print(probe(os.getpid()), '|', probe(1), '|', probe(999999))
```

Run it as a normal user. Then combine it with Lab 2.1 to probe a zombie.

**Exercise 4.5 (finding 5): a loop that cannot fail halfway.** The manager's `tear_down` loops over PIDs and catches only `ProcessLookupError`. Write the version where no single PID can abort the loop, where PIDs are de-duplicated, and where PIDs that are not alive are skipped. Compare with this sketch:

```python
for pid in set(running_pids):
    if not is_pid_running(pid):
        continue
    try:
        os.kill(pid, signal.SIGTERM)
    except OSError as e:            # ProcessLookupError and PermissionError are both OSError
        LoggerSQManager.warning(f'cannot signal {pid}: {e}')
```

**Check yourself:** Q4.1 What happens if SIGUSR1 arrives before the handler is installed? Q4.2 Does a returning handler interrupt `time.sleep(10)`? Q4.3 What does `PermissionError` from `os.kill` mean?

## Module 5: Writing signal handlers that cannot hurt you

**Concept.** A Python handler runs *inside your program*, at an arbitrary bytecode boundary of the main thread. It interrupts whatever the main thread was doing: halfway through a `save()`, inside a DB query, while holding a lock. Three things go wrong:

1. **State corruption.** The handler touches objects the interrupted code was in the middle of changing (a task status, a batch list, a DB connection in mid-protocol).
2. **Exceptions go to the wrong place.** If the handler raises, the exception surfaces in the interrupted code, as if *it* had raised. Any `except Exception` there swallows it.
3. **Re-entrancy.** A second signal can run the handler again before the first one has finished.

**Mental model:** a signal handler is an interrupt service routine. Do the minimum, then get out. Set a flag, and let the normal code path act on it at a safe moment.

**Lab 5.1: reproduce finding 2.** Predict how many tasks run and whether the loop stops.

```python
import os, signal, threading, time

def handler(signum, frame):
    raise RuntimeError('DB error inside the handler')    # stand-in for save() failing

signal.signal(signal.SIGUSR1, handler)
threading.Timer(1.0, os.kill, (os.getpid(), signal.SIGUSR1)).start()

for task in range(1, 4):                  # stand-in for process_batch
    try:
        print('task', task, 'running', flush=True)
        time.sleep(2)                     # stand-in for process_task
        print('task', task, 'finished', flush=True)
    except Exception as e:                # stand-in for the except in process_batch
        print('task', task, 'FAILED:', e, flush=True)
print('loop ended normally: the stop request was lost')
```

Task 1 is reported as failed, tasks 2 and 3 still run, and the worker never stops. In the real code the failure is plausible because the handler calls `save()` on the same DB connection that the interrupted code may be using. A stop request that can be swallowed is not a stop request.

**Lab 5.2: re-entrancy.** Two signals, 0.3 s apart; the handler takes a second.

```python
import os, signal, threading, time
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
time.sleep(3)
```

You should see depth 2: the handler interrupted itself. In your worker that means the unassign-and-save logic can run twice at the same time on the same lists.

**Lab 5.3: fix it.** Rewrite Lab 5.1 so that SIGUSR1 stops the loop after the current task completes. Check yourself against this:

```python
import os, signal, threading, time
stop = False

def handler(signum, frame):
    global stop
    stop = True                          # the only thing the handler does

signal.signal(signal.SIGUSR1, handler)
threading.Timer(1.0, os.kill, (os.getpid(), signal.SIGUSR1)).start()

for task in range(1, 4):
    if stop:                             # checkpoint, in normal context
        print('stop requested: handing back task', task, 'and the rest')
        break
    time.sleep(2)                        # the task runs to completion
    print('task', task, 'finished')
```

**The five rules.**

1. The handler sets a flag. Nothing else: no DB, no logging, no `sys.exit`, no locks.
2. Install handlers as the **first** thing a process does, before any slow initialisation.
3. Check the flag at checkpoints between units of work (and inside long units).
4. Make waits interruptible by sleeping in short slices (see `nap` in Module 6). This also covers the case where the OS delivers the signal to a thread other than the main one.
5. Do not call `threading.Event.set()` from a handler. `Event` uses a non-reentrant lock internally; if the signal lands while the main thread holds it, you deadlock. A plain bool is safer. For fancier designs use `signal.set_wakeup_fd` or a dedicated thread blocked in `signal.sigwait`.

One more detail from your handler: it ends with `sys.exit(0)`. That raises `SystemExit` *inside the interrupted code*, which unwinds through the `finally` block in `process_batch`. That block runs `save()` again after `tear_down` already closed the connections. It works by accident, because Django reconnects.

**Check yourself:** Q5.1 Why does an exception in a handler not stop the worker? Q5.2 Name two reasons not to do DB work in a handler. Q5.3 Why sleep in slices?

## Module 6: Graceful shutdown as a protocol

**Concept.** Stopping a pool of workers is a four-phase protocol. Every production system that restarts cleanly implements all four:

| Phase | Who | What |
| --- | --- | --- |
| 1. Request | manager | send the *stop* signal to every worker, once |
| 2. Drain | workers | finish the unit of work in progress, hand back unstarted work, exit 0 |
| 3. Enforce | manager | after a deadline, SIGKILL whoever is still alive |
| 4. Recover | next manager | the sweep re-queues what the killed workers left behind |

Design decisions that make it work:

- **One stop signal across all layers: SIGTERM.** systemd, `kill`, Docker, Kubernetes and `Process.terminate()` all send it. If workers treat SIGTERM as *finish and exit*, the atexit hook from Module 3 becomes a graceful stop request, and the `drop_signal` workaround and the separate SIGUSR1 disappear.
- **Define the unit of work.** The unit is what you never interrupt (one email send, one API call). Checkpoints sit between units.
- **Deadline.** Grace period greater than the longest normal unit, shorter than the supervisor's own timeout (Module 10).
- **Recovery is not optional.** SIGKILL, OOM kills and power loss skip phases 2 and 3 entirely, so correctness must never depend on a clean stop. Clean stops are an optimisation that avoids duplicate work.

**Reference implementation.** Save as `graceful_pool.py`. It is deliberately free of Django so you can experiment.

```python
#!/usr/bin/env python3
# graceful_pool.py: cooperative shutdown, reference design (Linux, Python 3.9+)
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


def send_email(task):
    # Stand-in for a non-idempotent side effect (Mailgun, SMS ...).
    time.sleep(1.0)


def worker_main(batch):
    stop = StopFlag()
    signal.signal(signal.SIGTERM, stop)            # 1. own your signals FIRST
    signal.signal(signal.SIGINT, signal.SIG_IGN)   #    Ctrl-C hits the whole process group; the manager coordinates
    done = []
    for i, task in enumerate(batch):
        if stop.requested:                         # 2. checkpoint between units of work
            log.info('stop requested: handing back %d unstarted task(s) %s', len(batch) - i, batch[i:])
            break                                  #    real code: UPDATE status=NotAssigned, worker_id=NULL
        send_email(task)                           # 3. a started task always completes
        done.append(task)
        log.info('task %s done', task)
    log.info('exiting cleanly, completed=%s', done)


class Manager:
    def __init__(self, grace=10.0):
        self.stop = StopFlag()
        self.grace = grace
        self.workers = []

    def spawn(self, batch):
        p = mp.Process(target=worker_main, args=(batch,), name=f'worker-{len(self.workers)}', daemon=True)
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


if __name__ == '__main__':
    m = Manager(grace=5.0)
    m.spawn(list(range(1, 6)))
    m.spawn(list(range(6, 11)))
    threading.Timer(2.5, os.kill, (os.getpid(), signal.SIGTERM)).start()   # simulate a restart
    m.run()
```

Notice what the design buys you: the handlers are one line long, a handler inherited from the manager is harmless (it only flips a flag on the child's own copy), the manager waits with a deadline instead of hanging in atexit, and everything works under `fork`, `spawn` and `forkserver` because the worker receives plain data.

**Lab 6.1: the clean restart.** Run it. Expected shape: at 2.5 s the manager asks both workers to stop; each finishes the task it is in the middle of, hands back its remaining tasks and exits 0. Verify that no task is half done and no task is lost.

**Lab 6.2: the stuck worker.** In `send_email`, add `if task == 3: time.sleep(60)`. The manager should log the SIGKILL escalation after 5 s and report exit code -9 for that worker and 0 for the other. In production the next manager's sweep re-queues the killed worker's tasks. Ask yourself: was task 3 sent or not? That question is Module 8.

**Lab 6.3: the orphan problem.** Run the script and `kill -9` the manager from another terminal. The workers carry on, because SIGKILL skips the atexit hook. Add a parent-death check: record `parent = os.getppid()` at the top of `worker_main` and treat `os.getppid() != parent` as a stop request at each checkpoint. Re-run and confirm the workers stop after their current task.

**Lab 6.4: automate it.** Restart behaviour should be a test, not a belief.

```python
import signal, subprocess, sys, time

def test_sigterm_finishes_current_task_and_hands_back_the_rest():
    p = subprocess.Popen([sys.executable, 'graceful_pool.py'],
                         stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True)
    time.sleep(1.5)
    p.send_signal(signal.SIGTERM)
    out, _ = p.communicate(timeout=15)
    assert p.returncode == 0
    assert 'handing back' in out
    assert 'SIGKILL' not in out
```

**How this maps to your code.** The manager's `tear_down` becomes: set a flag; the main loop leaves; `shutdown()` runs in normal context. The worker's `handler_signal_term` becomes a one-line flag setter; `process_batch` checks the flag between tasks and calls a `_hand_back_unstarted()` method that does the DB updates in normal context. Module 12 shows the actual diff.

**Check yourself:** Q6.1 Why is SIGTERM a better stop signal than SIGUSR1 here? Q6.2 What does phase 4 protect against? Q6.3 Why must the grace period be shorter than the supervisor's timeout?

## Module 7: Is that worker alive? Liveness and process identity

**Concept.** Your sweep asks one question: is the process that owns this task still doing the work? A PID alone cannot answer it reliably. Think of liveness checks as a ladder:

| Level | Technique | Catches | Misses |
| --- | --- | --- | --- |
| 0 | `os.kill(pid, 0)` | PID does not exist | zombies, recycled PIDs, other hosts |
| 1 | plus `/proc/PID/stat` state is not `Z` | zombies | recycled PIDs |
| 2 | plus process start time compared with the stored one | recycled PIDs | other hosts, hung workers |
| 3 | for your own children: the `Process` handle (`is_alive()`, `exitcode`) or a pidfd | everything, for children | non-children, after a manager restart |
| 4 | heartbeat or lease column in the DB | crashes, hangs, other hosts, containers | needs periodic writes |

Why recycling matters: PIDs are reused. After a reboot, or just after a long uptime, a dead worker's PID can belong to some other process. Your current `is_pid_running` handles the case where the new owner is another *user* (`PermissionError`). If the new owner runs as the same user, the check says alive forever and the dead worker's tasks stay assigned. And a PID is meaningful only on one host and in one PID namespace (containers have their own), so a shared DB with several servers needs the hostname stored next to it.

**Level 2 in Python (Linux).**

```python
import os

def read_proc(pid):
    # Return (state, starttime_ticks) or None. Linux only; works for other users' processes too.
    try:
        with open(f'/proc/{pid}/stat') as f:
            raw = f.read()
    except (FileNotFoundError, ProcessLookupError):
        return None
    fields = raw.rpartition(')')[2].split()    # the command name may contain spaces and parentheses
    return fields[0], int(fields[19])          # state is field 3, starttime is field 22 (1-based)

def is_same_live_process(pid, expected_starttime):
    info = read_proc(pid)
    if info is None:
        return False
    state, started = info
    return state != 'Z' and started == expected_starttime
```

The worker records its own identity at startup: `read_proc(os.getpid())[1]` plus `socket.gethostname()` (and optionally the boot id from `/proc/sys/kernel/random/boot_id`), stored alongside `worker_id`.

**Lab 7.1: test every case.**

```python
import os, time
# paste read_proc and is_same_live_process above
pid = os.fork()
if pid == 0:
    time.sleep(30)
    os._exit(0)
st = read_proc(pid)[1]
print('alive, right identity :', is_same_live_process(pid, st))        # True
print('alive, wrong identity :', is_same_live_process(pid, st + 1))    # False: a recycled PID
os.kill(pid, 9)
time.sleep(0.2)
print('zombie                :', is_same_live_process(pid, st))        # False, though kill(pid, 0) succeeds
os.waitpid(pid, 0)
print('gone                  :', is_same_live_process(pid, st))        # False
```

**Level 3: pidfd.** On Linux 5.3+ and Python 3.9+, `fd = os.pidfd_open(pid)` returns a handle that refers to *that* process even if the PID number is later reused, and `signal.pidfd_send_signal(fd, signal.SIGTERM)` signals it safely. Obtain it while you know the PID is yours (right after the fork). For children, keeping the `Process` objects achieves the same.

**Level 4: leases, the design I would choose.** Add a `heartbeat_at` column. A worker bumps it for its tasks between units of work (and every \~20 s inside long ones). The sweep rule becomes: a task in Assigned/Running whose heartbeat is older than the lease is an orphan candidate. Then:

- PID liveness is only a fast path (a dead PID means act now, without waiting for the lease).
- A worker that is alive but hung shows up as a stale heartbeat. Following your own docstring, alert instead of unassigning, because re-queuing a task that is still being processed causes duplicate sends.
- It works across hosts and containers, because it does not depend on the OS at all.

**Check yourself:** Q7.1 Name three ways `os.kill(pid, 0)` lies. Q7.2 What does a heartbeat give you that a PID check cannot? Q7.3 When is a pidfd useful?

## Module 8: Queue correctness: delivery semantics, idempotency, claiming

**Concept.** Everything before this module is about not losing control of processes. This module is about not losing or duplicating *work*. Consider one task through its life:

```
claim task  ->  [A]  ->  send email  ->  [B]  ->  mark FinishedSucceeded  ->  [C]
crash at A: nothing sent, retry is safe
crash at B: email SENT but DB says not done -> a retry sends a DUPLICATE
crash at C: fine
```

No amount of signal handling removes window B: SIGKILL, OOM kills and power cuts can always land there. The delivery models are:

- **At-most-once:** mark first, then send. A crash loses the email. Never retried.
- **At-least-once:** send first, then mark. A crash duplicates the email. Retried until confirmed.
- **Exactly-once effect:** at-least-once delivery combined with an **idempotent** effect (doing it twice equals doing it once). This is the only form that actually exists.

The pragmatic rule: decide per action type. A Sloneek user sync keyed by user id is naturally idempotent, so at-least-once is fine. An email or SMS is not, so you need one of:

1. **An idempotency key** sent to the provider, if the provider supports deduplication (check; many do not).
2. **A Sending state.** Commit `status=Sending` with an attempt id *before* the call; write the result after. After a crash, a task found in `Sending` has an **unknown outcome**: reconcile with the provider (look the message up by your own correlation id) or alert a human. Never blindly retry it.
3. **Recording the provider's message id** in the same transaction that marks success, so reconciliation is possible.

**Lab 8.1: watch the duplicate happen.**

```python
sent = []                                   # what the provider received
db = {1: 'assigned'}                        # task id -> status

def attempt(task, crash_at=None):
    if crash_at == 'A':
        raise SystemExit
    sent.append(task)                       # the side effect
    if crash_at == 'B':
        raise SystemExit
    db[task] = 'done'

for crash_at in ('A', 'B', None):
    sent.clear()
    db[1] = 'assigned'
    try:
        attempt(1, crash_at)
    except SystemExit:
        pass
    if db[1] != 'done':                     # naive recovery: retry whatever is not done
        attempt(1)
    print(f'crash at {crash_at}: emails sent = {len(sent)}')   # A:1  B:2  None:1
```

Exercise: add the `sending` state so that the crash-at-B case ends with exactly one email and an `unknown_outcome` flag instead of a retry.

**Interruption is not failure.** Two different events currently share one counter:

- *Failure:* the task ran and raised. `retry_count += 1`, set `not_start_before` with backoff. Correct.
- *Interruption:* the worker was stopped by a restart or died. The task did nothing wrong, so it must go back to `NotAssigned` with **no** increment. Your handler increments `retry_count` and sets `FinishedTerminated`, so a task running during five deploys hits the threshold of 5 and becomes `RetryCountExceeded`. Also verify that `get_for_manager` actually picks up `FinishedTerminated` tasks; if it does not, they are silently dropped.

A small hazard in the same code: `self.retry_delay[self.current_task.retry_count]` raises `KeyError` if the count exceeds the configured steps. Prefer `self.retry_delay.get(n, self.retry_delay[max(self.retry_delay)])`.

**Claiming work atomically.** Today the manager reads tasks and the worker assigns them later, with an in-memory hand-off in between: crash in that gap and the batch is gone. The standard pattern is to let the *worker* claim its tasks in one transaction using `FOR UPDATE SKIP LOCKED`, so concurrent claimers get disjoint rows without blocking each other.

**Lab 8.2: two terminals, psql.**

```sql
CREATE TABLE q (id serial PRIMARY KEY, status text NOT NULL DEFAULT 'new', worker text);
INSERT INTO q (status) SELECT 'new' FROM generate_series(1, 10);

-- terminal A
BEGIN;
SELECT id FROM q WHERE status = 'new' ORDER BY id LIMIT 3 FOR UPDATE SKIP LOCKED;   -- 1,2,3
-- leave the transaction open and switch to terminal B

-- terminal B
BEGIN;
SELECT id FROM q WHERE status = 'new' ORDER BY id LIMIT 3 FOR UPDATE SKIP LOCKED;   -- 4,5,6, not blocked
```

Repeat without `SKIP LOCKED` and watch terminal B hang. Then, in Django:

```python
from django.db import transaction

def claim_batch(action_type, size):
    with transaction.atomic():
        ids = list(
            SystemQueue.objects
            .select_for_update(skip_locked=True)
            .filter(action_type=action_type, status=TaskStatus.NotAssigned,
                    not_start_before__lte=get_current_utc_datetime())   # adapt to your null handling
            .order_by('id')                                             # use your repository's real ordering
            .values_list('id', flat=True)[:size]
        )
        SystemQueue.objects.filter(id__in=ids).update(status=TaskStatus.Assigned, worker_id=os.getpid())
    return ids
```

Called inside the worker, a crash before the transaction commits leaves the tasks untouched, and a crash after leaves them Assigned to a PID the sweep can check.

**Check yourself:** Q8.1 In which window does a duplicate email appear? Q8.2 Why must a restart not increment `retry_count`? Q8.3 What does `SKIP LOCKED` buy you?

## Module 9: Fork, connections and shared resources

**Concept.** Module 1's mental model applied: after `fork`, the parent and child hold the **same socket**. If that socket is a PostgreSQL connection, both processes now write requests and read responses on one byte stream. Neither can tell whose reply is whose. You get errors such as `lost synchronization with server`, SSL `bad record mac` failures, or, worse, a query result delivered to the wrong process.

**Lab 9.1: two readers, one socket.**

```python
import os, socket, time
a, b = socket.socketpair()
if os.fork() == 0:
    time.sleep(0.3)
    print('child  read:', a.recv(5))      # gets the SECOND chunk, which was meant for nobody
    os._exit(0)
b.send(b'AAAAABBBBB')
time.sleep(0.1)
print('parent read:', a.recv(5))          # gets the first chunk
time.sleep(0.5)
```

**Rules for forked workers.**

- Close shared connections in the parent **before** `fork` (you do: `dj_db.connections.close_all()`), so the child opens its own on first use. Django connections are lazy and per-thread, so nothing else is needed.
- The same applies to *every* client holding a socket: Redis pools (your Unix-socket instances), Elasticsearch clients, `requests.Session` objects. Recent redis-py pools detect a PID change and reset themselves, but verify that for your version; for the others, create them after the fork.
- Never use any connection inside a signal handler (Module 5): the interrupted code may be in the middle of a protocol exchange on the same connection.
- `dj_setup()` inside `before_start` is redundant under `fork` (apps are already loaded) and required under `spawn`. It also reapplies logging configuration, which is one more reason to do it after installing signal handlers, never before.

**Lab 9.2: prove your workers have their own sockets.** Start the manager with one worker running. Compare `ls -l /proc/MANAGER_PID/fd` with `ls -l /proc/WORKER_PID/fd` and look at the `socket:[inode]` numbers. The same inode in both processes is a shared connection and a bug. Use `ss -xp` for the Unix-socket Redis connections.

**Check yourself:** Q9.1 Why close DB connections before the fork, not after? Q9.2 How can you verify from outside that a worker has a private connection?

## Module 10: The supervisor decides what a restart really means

**Concept.** Your code does not run in a vacuum: systemd (or Docker, or Kubernetes) starts it and stops it. On stop, systemd sends a signal, waits `TimeoutStopSec` (default 90 s), then sends SIGKILL. Which processes receive the first signal depends on `KillMode`:

| KillMode | Signal at stop | Afterwards |
| --- | --- | --- |
| `control-group` (default) | SIGTERM to **every** process in the unit at the same time | after the timeout, SIGKILL to the rest |
| `mixed` | SIGTERM to the main process only | after the timeout, SIGKILL to all remaining processes |
| `process` | SIGTERM to the main process only | children are left running as orphans |
| `none` | nothing | you must do everything in `ExecStop` |

With the default mode your workers receive SIGTERM from systemd at the same moment as the manager. In the current design workers ignore SIGTERM (`drop_signal`) and depend on the manager's SIGUSR1; in the new design SIGTERM simply means *finish and exit*, so systemd, the manager and the atexit hook all agree. `mixed` is my preference for a manager that coordinates its own drain: it gets the signal first, runs its own deadline, and systemd's SIGKILL is the backstop.

A unit file for the new design (adapt names and paths):

```
[Unit]
Description=System Queue manager
After=network.target postgresql.service

[Service]
Type=simple
WorkingDirectory=/srv/datacruit_hr
ExecStart=/srv/venv/bin/python <your manager entry point>
KillSignal=SIGTERM
KillMode=mixed
TimeoutStopSec=120
Restart=on-failure
RestartSec=5

[Install]
WantedBy=multi-user.target
```

Rule: `TimeoutStopSec` > manager grace period > longest normal task. Check what a server actually uses with `systemctl show -p KillMode -p TimeoutStopUSec UNIT`.

`systemctl restart` is stop, wait until the unit is gone (or the timeout), then start. If stop really waits for the drain, the old and new manager never overlap. If the old manager exits early while workers keep running (finding 4's mirror image), you get two generations of workers touching the same queue.

Containers follow the same pattern with different numbers: Docker sends SIGTERM and SIGKILL after 10 s by default (`docker stop -t`), Kubernetes uses `terminationGracePeriodSeconds` (30 s default). One trap: a process running as PID 1 in a container gets no default signal actions from the kernel, so an unhandled SIGTERM is ignored. Install a handler (you will) and use an init such as `tini` (`docker run --init`) for reaping.

**Lab 10.1: the stubborn process.**

```python
# stubborn.py
import signal, time
signal.signal(signal.SIGTERM, signal.SIG_IGN)
print('ignoring SIGTERM', flush=True)
while True:
    time.sleep(1)
```

```
systemd-run --user --unit=stubborn -p TimeoutStopSec=5 python3 /full/path/stubborn.py
time systemctl --user stop stubborn         # about 5 seconds
journalctl --user -u stubborn -n 20         # find the stop timeout and the SIGKILL
```

**Lab 10.2: who gets the signal?**

```python
# tree.py: a parent with one child; both log the signals they receive and carry on
import multiprocessing as mp, os, signal, time

def log_it(signum, frame):
    print(f'pid {os.getpid()} got {signal.Signals(signum).name}', flush=True)

def child():
    signal.signal(signal.SIGTERM, log_it)
    while True:
        time.sleep(1)

if __name__ == '__main__':
    signal.signal(signal.SIGTERM, log_it)
    mp.Process(target=child).start()
    while True:
        time.sleep(1)
```

Run it twice with `-p KillMode=control-group` and `-p KillMode=mixed` (plus `-p TimeoutStopSec=4`), stop each unit and read the journal. In the first both processes log SIGTERM; in the second only the parent does.

**Check yourself:** Q10.1 What does the default `KillMode` do at stop? Q10.2 Why must `TimeoutStopSec` exceed your own grace period?

## Module 11: The debugging toolbox

**See who is who.** `ps -eo pid,ppid,pgid,stat,etime,cmd --forest` and `pstree -ps PID` show the tree; a `Z` in `stat` is a zombie, `D` is uninterruptible I/O wait (a process in `D` will not react to signals until the I/O completes).

**See which signals a live process handles.** The kernel exposes it in `/proc/PID/status` as hex bit masks: `SigCgt` (caught), `SigIgn` (ignored), `SigBlk` (blocked), `SigPnd` (pending). Bit *n-1* is signal *n*.

```python
import signal, sys

def decode(mask_hex):
    mask = int(mask_hex, 16)
    return [s.name for s in signal.Signals if 0 < s.value < 65 and mask & (1 << (s.value - 1))]

for line in open(f'/proc/{sys.argv[1]}/status'):
    if line.startswith(('SigCgt', 'SigIgn', 'SigBlk', 'SigPnd')):
        name, value = line.split()
        print(name, decode(value))
```

**Lab 11.1:** run it against a worker from `graceful_pool.py` and against the manager. You should see SIGTERM in `SigCgt` and SIGINT in `SigIgn` for the worker. Then run it against a worker of your *current* design to see exactly which handlers it has, and when (before or after `dj_setup`).

**Watch signals and waits happen.** `sudo strace -f -tt -p MANAGER_PID -e trace=kill,wait4` prints every `kill()` the manager issues and every reaped child, and shows incoming signals as `--- SIGTERM ... ---`. Attach before triggering the restart.

**See where a stuck worker is stuck.** `py-spy dump --pid WORKER_PID` prints its Python stack without stopping it. Or prepare in advance:

```python
import faulthandler, signal
faulthandler.register(signal.SIGUSR2, all_threads=True)   # kill -USR2 PID dumps every thread's stack to stderr
```

**See file descriptors and sockets.** `ls -l /proc/PID/fd`, `lsof -p PID`, `ss -xp` (Unix sockets, your Redis instances), `ss -tnp` (TCP).

**Log like an investigator.** Every log line should carry the PID, the task id and the phase. Log: shutdown requested, each worker signalled, each worker exited (with exit code), each escalation, each task handed back, each sweep unassignment with the reason. Exit codes tell the story: 0 clean, positive = Python exception or `sys.exit(n)`, negative = killed by signal (-9 SIGKILL, -15 SIGTERM).

**Lab 11.2: the chaos checklist.** Run these on a testing server and write down what *actually* happened next to what should have:

| # | Action | Expected outcome |
| --- | --- | --- |
| 1 | SIGTERM the manager mid-batch | workers finish the current task, hand back the rest, exit 0; manager exits 0 within the grace period |
| 2 | SIGKILL one worker mid-task | sweep unassigns its tasks on the next loop; one alert; no zombie left behind |
| 3 | SIGKILL the manager | workers notice the parent is gone, stop after the current task |
| 4 | SIGSTOP one worker (simulates a hang) | PID is alive, so no unassign; stale heartbeat or long-running alert fires |
| 5 | Stop Postgres for 30 s, then start it | no crash loop; no task lost; no task processed twice |
| 6 | `systemctl restart` twice in a row | no overlap of generations, no duplicate sends |
| 7 | Restart six times during one long task | `retry_count` unchanged |

**Check yourself:** Q11.1 How do you see which signals a process catches? Q11.2 Name two ways to find out where a hung worker is stuck.

## Module 12: Capstone: the refactor, in seven small steps

Ship small, independently valuable changes. Each row has a *done when* that is an executable test from the labs.

| PR | Change | Done when |
| --- | --- | --- |
| 1 | Harden `tear_down` (Exercise 4.5) and call `multiprocessing.active_children()` at the top of the main loop | a stale or foreign PID in the DB no longer aborts shutdown; a crashed worker's tasks are unassigned within one loop |
| 2 | Worker: handlers first, flag-only, SIGTERM and SIGUSR1 both, checkpoint between tasks, `_hand_back_unstarted()` | Lab 6.1 style test against the real worker with a fake task |
| 3 | Manager: keep `Process` handles; `shutdown()` = SIGTERM, join with deadline, then `kill()`; non-zero exit on crash | Lab 6.2 style test: a stuck worker is killed after the grace period |
| 4 | Semantics: interruption is not failure (no `retry_count` increment, back to `NotAssigned`); safe `retry_delay` lookup | six restarts mid-task leave `retry_count` unchanged |
| 5 | Identity: hostname plus start time, or a heartbeat lease | Lab 7.1 recycled-PID case passes |
| 6 | `Sending` state with reconciliation for non-idempotent actions | Lab 8.1 crash-at-B case sends at most one email |
| 7 | systemd unit: `KillMode=mixed`, `TimeoutStopSec` above the grace period | Lab 10.1 style test with `systemctl stop` |

**Rollout note.** Keep the SIGUSR1 handler on workers until every manager is upgraded: during a deploy an *old* manager will still send SIGUSR1 to *new* workers.

**Target shape of the worker** (keeps your class interface; elided parts unchanged):

```python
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
```

**Target shape of the manager:**

```python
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
    stop = StopFlag()                                         # from Module 6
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
```

**The final exam.** Q12.1 Walk through `systemctl restart` in the old design and the new one, step by step. Q12.2 After PRs 1 to 3 only, which findings remain? Q12.3 Why keep the SIGUSR1 handler during rollout? Q12.4 After a crash you find a task in `Sending`. What do you do?

## Answer key

**M1.** Q1.1 No: memory is copy-on-write, each process changes its own copy. Q1.2 `fork` copies the fd table, but the entries point at the same open file description, which holds the offset.

**M2.** Q2.1 Only a process-table entry (PID and exit status), no memory. Q2.2 PID 1 or the nearest subreaper. Q2.3 `kill(pid, 0)` succeeds for an unreaped zombie, so the sweep thinks the worker is alive and leaves its tasks assigned; if that also blocks spawning, nothing ever reaps it.

**M3.** Q3.1 It terminates the child when the parent exits normally (atexit `terminate()` then `join()`); it does not detach anything. Q3.2 The atexit `join()` has no timeout, so a child that ignores or slowly handles SIGTERM blocks the parent's exit. Q3.3 The child was killed by signal 15 (SIGTERM).

**M4.** Q4.1 The default action runs: the process terminates immediately with no cleanup. Q4.2 No: the sleep resumes (PEP 475) unless the handler raises. Q4.3 The process exists but belongs to another user: a recycled PID or somebody else's process.

**M5.** Q5.1 The exception surfaces in the interrupted code, where `except Exception` treats it as a task failure and the loop carries on. Q5.2 Any two of: the interrupted code may be using the same connection; the handler can fail and raise; blocking in a handler stalls everything; re-entrancy; locks held by the interrupted code. Q5.3 So the main thread notices the flag promptly even when the signal went to another thread, and a returning handler does not leave you stuck in a long sleep.

**M6.** Q6.1 It is what systemd, Docker and `terminate()` send, so one meaning works at every layer; SIGUSR1 kills a process that has not installed a handler. Q6.2 Anything that skips phases 2 and 3: SIGKILL, OOM, crashes, power loss. Q6.3 Otherwise the supervisor SIGKILLs everything before your own escalation runs.

**M7.** Q7.1 Zombies, recycled PIDs, other hosts or PID namespaces. Q7.2 It works across hosts, does not depend on PID identity, and reveals a worker that is alive but hung. Q7.3 To hold a stable reference to a process you started, so that you can never signal a recycled PID.

**M8.** Q8.1 After the send and before the success is recorded. Q8.2 An interruption is not the task's fault; repeated deploys would exhaust its retries. Q8.3 Concurrent claimers get disjoint rows without blocking each other.

**M9.** Q9.1 Both processes would share one socket and corrupt each other's protocol stream. Q9.2 The `socket:[inode]` numbers in `/proc/PID/fd` differ between manager and worker (use `ss -xp` for Unix sockets).

**M10.** Q10.1 SIGTERM to every process in the unit, then SIGKILL to the rest after `TimeoutStopSec`. Q10.2 Otherwise systemd kills everything before your drain and escalation complete.

**M11.** Q11.1 `SigCgt` and `SigIgn` in `/proc/PID/status`. Q11.2 `py-spy dump`, `faulthandler.register`, or `strace` to see the blocking syscall.

**M12.** Q12.1 *Old:* SIGTERM to the manager (and to workers too under the default `KillMode`, which they ignore); manager reads PIDs from the DB, sends SIGUSR1 (a stale PID can abort the loop); workers abort mid-task inside a handler, mark tasks terminated with a retry burned; manager calls `sys.exit` and hangs in atexit `join()` until systemd's timeout SIGKILLs everything. *New:* SIGTERM to the manager; flag set; loop leaves; `shutdown()` SIGTERMs workers; each worker finishes its current task, hands back the rest and exits 0; the manager joins with a deadline, kills stragglers and exits 0; systemd starts the new manager only now; its sweep repairs whatever a killed worker left. Q12.2 Duplicate sends and wrong retry accounting (PR 4 and 6), PID recycling and cross-host identity (PR 5), and the supervisor's kill behaviour (PR 7). Q12.3 During a deploy an old manager still sends SIGUSR1 to new workers, which would otherwise be killed by the default action. Q12.4 Treat the outcome as unknown: reconcile against the provider by correlation id, or alert a human; never retry blindly.

## Cheat sheet

- fork copies references, not resources: shared sockets, shared file offsets.
- A zombie is dead but unreaped; `kill(pid, 0)` still succeeds. Reap with `active_children()`, `join()` or `is_alive()`.
- `daemon=True` means terminated at parent exit (SIGTERM then an unbounded `join`). It does not detach.
- SIGKILL and SIGSTOP cannot be caught; an unhandled SIGUSR1 kills the process.
- Handlers set a flag. Install them first. Check at checkpoints. Sleep in slices.
- Stop protocol: request, drain, enforce, recover. Recovery matters most.
- One stop signal everywhere: SIGTERM. Grace period < supervisor timeout.
- A PID is not an identity: add start time and hostname, or use a heartbeat lease.
- Interruption is not failure: do not burn retries on restarts.
- Non-idempotent effects need a `Sending` state or an idempotency key.
- Never share DB, Redis or HTTP clients across fork.
- `/proc/PID/status` (SigCgt), `strace`, `py-spy`, `faulthandler`, `ss -xp`.

## Further reading

- W. Richard Stevens and Stephen Rago, *Advanced Programming in the UNIX Environment*: the chapters on process control and signals.
- Michael Kerrisk, *The Linux Programming Interface*: process creation and termination, signals, process groups.
- Python documentation: the `signal` module, the `multiprocessing` module (programming guidelines), and PEP 475.
- Martin Kleppmann, *Designing Data-Intensive Applications*: the chapters on the trouble with distributed systems and on stream processing (delivery guarantees and idempotence).
- Michael Nygard, *Release It!*: stability patterns such as timeouts, bulkheads and graceful degradation.
- Man pages: `signal(7)`, `kill(2)`, `wait(2)`, `systemd.kill(5)`, `proc(5)`; PostgreSQL docs on explicit locking and `SKIP LOCKED`.
