# PREDICT: how many lines are printed in total, and which values appear?
import os

n = 0
for _ in range(2):
    if os.fork() == 0:
        n += 1
os.write(1, f'{n}\n'.encode())      # one write per line: lines from different processes cannot interleave
try:
    while True:
        os.wait()
except ChildProcessError:
    pass
