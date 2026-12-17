# PREDICT: what do the two lines print?
import os
import time

pid = os.fork()
if pid == 0:
    os._exit(0)
time.sleep(0.3)


def alive(p):
    try:
        os.kill(p, 0)
        return True
    except ProcessLookupError:
        return False


print(alive(pid))
os.waitpid(pid, 0)
print(alive(pid))
