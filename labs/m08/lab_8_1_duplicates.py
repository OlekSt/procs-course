# Lab 8.1: watch the duplicate happen.
# PREDICT the three counts. Exercise: add a 'sending' state so that crash-at-B
# ends with exactly one email and an unknown_outcome flag instead of a retry.
sent = []                                   # what the provider received
db = {1: 'assigned'}                        # task id -> status


def attempt(task, crash_at=None):
    if crash_at == 'A':
        raise SystemExit
    sent.append(task)                       # the side effect
    if crash_at == 'B':
        raise SystemExit
    db[task] = 'done'


for crash_at in ('A', 'B', None):
    sent.clear()
    db[1] = 'assigned'
    try:
        attempt(1, crash_at)
    except SystemExit:
        pass
    if db[1] != 'done':                     # naive recovery: retry whatever is not done
        attempt(1)
    print(f'crash at {crash_at}: emails sent = {len(sent)}')
