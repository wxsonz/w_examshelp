idk bruh i was going to do C10 but then i realize i have skill issue.
so i waste tokens making things for people in my pool instead.

# ExamsHelp ⚡

Practise the 42 exams in your terminal. Needs only Python 3.10+ and `gcc`.

```bash
./examshelp
```

Write your code where the dashboard says (e.g. `rendu/aff_a/aff_a.c`), then run
`grademe`. No git needed. It compiles with `-Wall -Wextra -Werror` and compares
output byte for byte, like the real exam.

## Commands

| Command | What it does |
|---|---|
| `subject` / `hint` | Read the assignment / what to watch out for |
| `grademe` | Compile and test what is in `rendu/` |
| `status` | Session, exam, level, current exercise |
| `list` | This exam's exercises (`list all` for every exam) |
| `exam` | List exams; `exam 03` or `exam extra` switches |
| `examselect` | Jump to an exercise by name; `examselect fizz` works |
| `skip` | Move to another exercise |
| `lang en\|th` | English or ไทย (`lang thai` works too) |
| `archive` / `history` | Save `rendu/` to `history/` / list past sessions |
| `reset` | Wipe all progress (asks first) |
| `version` | Show the version and check for updates |
| `exit` | Archive and quit; your code in `rendu/` is kept |

Every command also works one-shot: `./examshelp grademe`.

## What's inside

- **75 exercises, 437 tests**, in four exams that match the real 2026 Piscine
  pool. An exercise can sit at a different level in each exam. Exercises not in
  the pool are marked `*`; the `extra` track is drill only.
- **Grading you can trust:** every expected output comes from running a
  reference solution, and the build rejects any exercise that a do-nothing stub
  can pass.
- **English and Thai** throughout. Per-exercise hints are English only.
- **Updates:** checked in the background at most once a day, and shown on the
  next start. `EXAMSHELP_NO_UPDATE_CHECK=1` turns that off.

## Adding an exercise

Each exercise is one folder of plain files in `engine/exercises/`: a real `.c`
reference, the subjects, `exercise.conf`, and a `tests` file with one argv per
line. You never write expected output. `engine/pack/loader.py` documents the
format.

```bash
python3 -m engine.scripts.new_exercise alen --exams exam_01/4   # a skeleton that builds
python3 -m engine.scripts.build_db --only alen                  # verify it
python3 -m engine.scripts.build_db                              # rebuild engine/config/ (never edit it)
python3 -m engine.scripts.audit_corpus                          # compare with real subjects in references/
```

## Working on the engine

```bash
make install   # once: flake8, mypy, ruff via uv
make check     # 42's flake8 + mypy, mypy --strict, format, build check, selftest
```

CI runs `make check` on Python 3.10.

Good luck with your studies.
