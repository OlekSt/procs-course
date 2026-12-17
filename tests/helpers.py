import os
import select
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def run(script, *args, timeout=30, **kw):
    """Run a script from the repo; return (CompletedProcess, wall_seconds)."""
    start = time.monotonic()
    r = subprocess.run([sys.executable, str(ROOT / script), *map(str, args)],
                       capture_output=True, text=True, timeout=timeout, **kw)
    return r, time.monotonic() - start


class Live:
    """A running script whose stdout we can read line by line with a timeout."""

    def __init__(self, script, *args):
        self.p = subprocess.Popen([sys.executable, '-u', str(ROOT / script), *map(str, args)],
                                  stdout=subprocess.PIPE, stderr=subprocess.STDOUT)
        self.buf = b''

    def readline(self, timeout=10):
        end = time.monotonic() + timeout
        fd = self.p.stdout.fileno()
        while b'\n' not in self.buf:
            left = end - time.monotonic()
            if left <= 0:
                raise TimeoutError(f'no line within {timeout}s; buffer={self.buf!r}')
            if select.select([fd], [], [], left)[0]:
                chunk = os.read(fd, 4096)
                if not chunk:
                    break
                self.buf += chunk
        line, _, self.buf = self.buf.partition(b'\n')
        return line.decode()

    def read_all(self, timeout=30):
        out, _ = self.p.communicate(timeout=timeout)
        return (self.buf + out).decode()

    def send(self, sig):
        self.p.send_signal(sig)

    def kill(self):
        if self.p.poll() is None:
            self.p.kill()
            self.p.wait()
