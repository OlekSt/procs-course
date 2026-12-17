# Lab 1.1: copy-on-write.
# PREDICT first: what does each process print for x?
import os

print(f'parent pid={os.getpid()} ppid={os.getppid()}', flush=True)
x = 1
pid = os.fork()
if pid == 0:                      # child
    x += 100                      # the child changes ITS copy
    print(f'child  pid={os.getpid()} ppid={os.getppid()} x={x}', flush=True)
    os._exit(0)                   # not sys.exit: see the course note
os.waitpid(pid, 0)
print(f'parent x={x}')            # still 1
