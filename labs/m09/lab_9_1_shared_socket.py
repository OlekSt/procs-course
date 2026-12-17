# Lab 9.1: two readers, one socket. PREDICT who reads which chunk.
import os
import socket
import time

a, b = socket.socketpair()
if os.fork() == 0:
    time.sleep(0.3)
    print('child  read:', a.recv(5), flush=True)      # gets the SECOND chunk, which was meant for nobody
    os._exit(0)
b.send(b'AAAAABBBBB')
time.sleep(0.1)
print('parent read:', a.recv(5))          # gets the first chunk
time.sleep(0.5)
