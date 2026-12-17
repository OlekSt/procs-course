# PREDICT: what does the file contain at the end?
# (Hint: think about what the child inherits besides the file descriptor.)
import os
import tempfile

path = tempfile.mkstemp()[1]
f = open(path, 'w')
f.write('A')
pid = os.fork()
if pid == 0:
    f.write('C')
    f.close()
    os._exit(0)
os.waitpid(pid, 0)
f.write('B')
f.close()
print(open(path).read())
os.unlink(path)
