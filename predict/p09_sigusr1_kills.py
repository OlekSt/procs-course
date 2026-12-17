# PREDICT: which lines print, and what is the exit status of the process?
import os
import signal

print('before', flush=True)
os.kill(os.getpid(), signal.SIGUSR1)
print('after', flush=True)
