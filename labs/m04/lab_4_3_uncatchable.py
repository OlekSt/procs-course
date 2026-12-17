# Lab 4.3: what cannot be caught.
import signal

for s in (signal.SIGKILL, signal.SIGSTOP):
    try:
        signal.signal(s, lambda *a: None)
    except OSError as e:
        print(s.name, 'cannot be caught:', e)
