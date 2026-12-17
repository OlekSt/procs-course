# Adding exercises

## A new predict-the-output exercise (three files)

1. `predict/pNN_short_name.py`. The first line is a comment starting `# PREDICT:` that says what the learner must
   predict. Keep it short, deterministic where possible, and under about 5 seconds.
2. `answers/pNN.expected`: the exact stdout. Optional header lines:
   ```
   #mode: sorted      compare lines sorted (use when process scheduling changes the order)
   #exit: -10         expected exit status (negative = killed by that signal)
   #time: 2.5-8       wall time must fall in this range, in seconds
   ```
3. `answers/pNN.md`: the explanation, with a pointer to the module that teaches the idea.

Run `pytest tests/test_predict.py -k pNN`. The suite also fails if an exercise has no written answer.

## Making output deterministic

- Flush: `print(..., flush=True)`. Forked children and pipes make buffering surprising.
- When several processes print into the same pipe, use one `os.write(1, b'...\n')` per line. `print` can emit the text and the newline as two writes, and lines from different processes then interleave (this made `p01` flaky until it was fixed).
- Never rely on timing under 0.3 s; use `Timer(0.5, ...)` and `sleep(1)` style margins.
- If the order is not guaranteed, use `#mode: sorted` instead of adding sleeps.
- Reap every child you start, so tests do not leave zombies behind.

## A new lab

Put it in `labs/mNN/lab_N_M_name.py`, add a test to `tests/test_labs.py` (use `helpers.run` for scripts that end,
`helpers.Live` for scripts you need to signal), and a line in `docs/00-index.md`.
