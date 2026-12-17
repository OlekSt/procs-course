# Lab 4.4: what os.kill(pid, 0) really tells you. Run as a normal user.
import os


def probe(pid):
    try:
        os.kill(pid, 0)
        return 'exists (alive, OR a zombie)'
    except ProcessLookupError:
        return 'no such process'
    except PermissionError:
        return 'exists but belongs to another user'


print(probe(os.getpid()), '|', probe(1), '|', probe(4194303))
