# PREDICT: what is printed?
import signal

try:
    signal.signal(signal.SIGKILL, lambda *a: None)
except OSError as e:
    print('OSError', e.errno)
