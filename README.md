# procs-course

Hands-on labs for **processes, signals and workers** on Linux with Python: fork, zombies, `multiprocessing`,
signal handlers, graceful shutdown, liveness checks, queue correctness and systemd. The case study is a
real-world task-queue manager with forked workers, and every lab is runnable and tested.

> **Linux only.** The labs rely on `fork`, `/proc` and POSIX signals. macOS and Windows are not supported.
> **The labs fork processes and send signals.** Run them on a scratch machine or VM, never on a production host.

## Quick start

```bash
python3 -m venv .venv && . .venv/bin/activate
pip install -r requirements.txt
pytest                      # every lab and predict exercise is verified (about 35 s)
```

Requirements: Python 3.9+ (CI runs 3.10 to 3.14), `ps`, optional `pstree`, `strace`, `py-spy`; systemd for Module 10;
PostgreSQL (scratch database) for Lab 8.2.

## How the repo is organised

| Path | What is in it |
|---|---|
| `docs/` | the course text (see `docs/00-index.md`) |
| `labs/mNN/` | one runnable file per lab, grouped by module |
| `predict/` | **predict-the-output** exercises: read, guess, run |
| `answers/` | expected output (`.expected`, used by tests) and explanations (`.md`) for each predict exercise |
| `src/` | `graceful_pool.py` (reference shutdown design), `procinfo.py` (process identity helpers) |
| `snippets/` | Django-flavoured target code for the capstone (not runnable here) |
| `tools/predict.py` | the interactive trainer |
| `tests/` | pytest suite that runs everything |

## The predict-the-output exercises

```bash
python3 tools/predict.py --list
python3 tools/predict.py p04      # shows the code, waits for your written prediction, runs it, explains it
make predict N=p04                # same thing
```

Rule of the game: write your prediction down *before* pressing Enter. Output, order, timing and exit status all count.
A wrong prediction is the most valuable moment in the course. Do not open `answers/` first.

Add your own: see [CONTRIBUTING.md](CONTRIBUTING.md).

## Using the labs

Most labs are plain scripts: `python3 labs/m02/lab_2_1_zombie.py`. A few need a second terminal (they print their
PID and tell you which `kill` to send). Module 10 labs use `systemd-run --user`; the commands are in the file headers.

## Putting your course text in `docs/`

Export the course document as Markdown and save it as `docs/course.md`. `docs/00-index.md` maps modules to labs.
