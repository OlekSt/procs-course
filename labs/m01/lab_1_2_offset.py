# Lab 1.2: shared file offset after fork.
# PREDICT: what does the file contain at the end?
import os
import tempfile

fd, path = tempfile.mkstemp()
pid = os.fork()
if pid == 0:
    os.write(fd, b'child ')
    os._exit(0)
os.waitpid(pid, 0)
os.write(fd, b'parent')
print(repr(open(path).read()))     # 'child parent': one shared offset, not two files
os.unlink(path)
