# Course index

The full text lives in `course.md` (export it from the course document). This index maps each module to its code.

| Module | Topic | Labs / code |
|---|---|---|
| 1 | What a process is | `labs/m01/`, predict p01, p07 |
| 2 | Exit, wait, zombies, orphans | `labs/m02/`, predict p03 |
| 3 | `multiprocessing.Process` in depth | `labs/m03/`, predict p02, p06, p10 |
| 4 | Signals | `labs/m04/`, predict p04, p08, p09 |
| 5 | Writing signal handlers that cannot hurt you | `labs/m05/`, predict p05 |
| 6 | Graceful shutdown as a protocol | `src/graceful_pool.py`, `tests/test_graceful_pool.py` |
| 7 | Liveness and process identity | `src/procinfo.py`, `labs/m07/` |
| 8 | Queue correctness | `labs/m08/`, `snippets/claim_batch.py`, predict p11 |
| 9 | Fork, connections, shared resources | `labs/m09/` |
| 10 | The supervisor (systemd) | `labs/m10/` (needs `systemd-run --user`) |
| 11 | The debugging toolbox | `labs/m11/sigdecode.py` |
| 12 | Capstone refactor | `snippets/baseworker_target.py`, `snippets/manager_target.py` |

Exercises 4.5, 8.1 (the `sending` state), 6.3 (parent-death check, already in `graceful_pool.py`) and the chaos
checklist in Module 11 are written exercises in the course text.
