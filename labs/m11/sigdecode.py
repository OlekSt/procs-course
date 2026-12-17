# Lab 11.1: which signals does a live process catch, ignore, block?  python3 sigdecode.py <pid>
import signal
import sys


def decode(mask_hex):
    mask = int(mask_hex, 16)
    return [s.name for s in signal.Signals if 0 < s.value < 65 and mask & (1 << (s.value - 1))]


if __name__ == '__main__':
    pid = sys.argv[1] if len(sys.argv) > 1 else 'self'
    for line in open(f'/proc/{pid}/status'):
        if line.startswith(('SigCgt', 'SigIgn', 'SigBlk', 'SigPnd')):
            name, value = line.split()
            print(name, decode(value))
