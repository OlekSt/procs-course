"""Process identity helpers (Linux only). See Module 7."""
import os


def read_proc(pid):
    # Return (state, starttime_ticks) or None. Works for other users' processes too.
    try:
        with open(f'/proc/{pid}/stat') as f:
            raw = f.read()
    except (FileNotFoundError, ProcessLookupError):
        return None
    fields = raw.rpartition(')')[2].split()    # the command name may contain spaces and parentheses
    return fields[0], int(fields[19])          # state is field 3, starttime is field 22 (1-based)


def is_same_live_process(pid, expected_starttime):
    info = read_proc(pid)
    if info is None:
        return False
    state, started = info
    return state != 'Z' and started == expected_starttime


def kill_zero(pid):
    # The weak check from Level 0 of the ladder.
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
