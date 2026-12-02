idk bruh i was going to do C10 but then i realize i have skill issue.
so i waste tokens making things for people in my pool instead.

# ExamsHelp ⚡

A zero-dependency CLI for practising the 42 exams. Python 3.10+ and `gcc`, nothing
else to install.

```bash
./examshelp
```

Put your code in the exercise folder the dashboard points at — for example
`rendu/aff_a/aff_a.c` — save, and run `grademe`. No git, no push, no commit.

The shell scrolls like a normal shell: each command prints below the last, and
your terminal's own scrollback is the history.

## Language

The whole interface speaks English and Thai. `lang th` and `lang en` both work,
and so do `lang thai`, `lang english`, `lang ไทย` — case-insensitive. The current
language sits in the prompt, so it is always in view:

```
🇹🇭 ไทย swift-panda-matcha ❯
```

Subjects, the interface, hints and grading feedback are all translated. The
per-exercise notes written in the pack (`hints=[...]`) are still English only, so
a Thai session shows Thai advice followed by English exercise-specific notes.

## What makes the grading trustworthy

Every exercise ships a **reference solution**. The expected output of every test
is produced by compiling and running that reference, never written by hand, so a
subject and its tests cannot disagree. The build also compiles a do-nothing stub
for each exercise and **refuses to ship any exercise that the stub can pass**.

Currently 75 exercises, 437 tests, all verified.

## Exams, not one long ladder

The pack mirrors the real 2026 Piscine pool: four exams, each with its own levels,
and an exercise sits at a *different* level in each exam it appears in
(`repeat_alpha` is exam 01 level 5 and exam 02 level 0). `exam` lists them and
switches; progress is tracked per exam, and solving an exercise counts wherever
it appears.

Exercises the 2026 pool does not contain but which clearly belong on a ladder
are placed there by judgement and marked `*` in `list`, with a note on the
subject — `ft_putchar` is easier than anything at exam 01 level 0, and exam 04
level 3 held a single exercise until `eval_expr` and `permutations` joined it.
The 59 exercises the pool *does* contain sit exactly where the real exams put
them; `audit_corpus.py` fails the build if that ever drifts.

A fifth track, `extra`, is what is left: `ft_printf` and `n_queens`, which are
not exam material by any reading and stay as pure drill.

## Updates

`version` reports the version and checks whether a newer one has been published.
The shell also checks quietly in the background, at most once a day, on a
thread, and tells you on the *next* start — nothing ever waits on the network,
and a machine that is offline sees no error. `EXAMSHELP_NO_UPDATE_CHECK=1` turns
it off entirely.

Your submission is compiled with `-Wall -Wextra -Werror` and compared byte for
byte, so a missing trailing newline fails — as it does in the real exam. Function
exercises are linked against a harness that supplies `main()`, with your own
headers on the include path, so multi-file exercises like the `ft_list_*` family
work properly.

## Commands

| Command | Description |
|---|---|
| `subject` | Read the current assignment |
| `hint` | What to watch out for on this exercise |
| `grademe` | Compile and test what is in `rendu/` |
| `status` | Session, exam, level, and current exercise |
| `list` | This exam's exercises; `list all` for every exam |
| `exam` | List the exams; `exam 03` or `exam extra` switches |
| `examselect` | List every exercise; `examselect fizzbuzz` jumps straight to one |
| `skip` | Move to another exercise, and show its subject |
| `lang en\|th` | Switch language (English / ไทย) |
| `archive` | Snapshot `rendu/` into `history/` |
| `history` | Past archived sessions |
| `reset` | Wipe all progress and start over (asks first) |
| `version` | Show the version and check for updates |
| `exit` | Archive and quit |

Every command also works as a one-shot: `./examshelp grademe`.

`examselect` takes a fragment, so `examselect fizz` reaches `fizzbuzz` and
`examselect putstr` reaches `ft_putstr`. If the fragment fits several exercises
it says which; if it fits none it offers the closest names instead of failing
flat. Jumping moves the exam and level with you.

Quitting archives your session to `history/<session-name>/` but **leaves
`rendu/` alone**. Only `reset` clears your code, and it asks first.

## Adding or changing exercises

One exercise is one directory of ordinary files under `engine/exercises/` — a
real `.c` reference, plain-text subjects, a small config, one test per line. No
Python and no escaping, and adding one touches nobody else's files.

```bash
python3 -m engine.scripts.new_exercise alen --exams exam_01/4
python3 -m engine.scripts.build_db --only alen
```

The skeleton it writes already builds, so you can watch it pass and then change
one thing at a time:

```
engine/exercises/alen/
├── exercise.conf      exams : exam_01/4        where it sits
│                      allowed : write          what may be called
├── subject.en.txt     the subject, as the student reads it
├── subject.th.txt
├── alen.c             your reference — gcc compiles it directly
├── tests              $ hello        one test per line, shell-quoted
│                      $              a bare $ means no arguments
└── hints.en.txt       optional, hints separated by blank lines
```

`harness.c` (required for function exercises), `stub.c` and any extra reference
files such as `ft_list.h` are picked up just by being there. `engine/pack/loader.py`
documents the format in full.

**You never write the expected output.** The build runs your reference and
records what it printed, which is why a subject and its tests cannot drift
apart — and why the reference has to be right.

`engine/config/` is generated; don't edit it.

```bash
python3 -m engine.scripts.build_db            # rebuild and verify
python3 -m engine.scripts.build_db --check    # verify without writing
python3 -m engine.scripts.build_db --only ft_split
```

The build fails loudly if a reference does not compile, if its output is
non-deterministic, if a shell transcript written into a subject is not what the
reference actually prints, or if a do-nothing stub passes.

```bash
python3 -m engine.scripts.selftest       # grade every reference and every stub
python3 -m engine.scripts.audit_corpus   # compare the pack to real exam subjects
```

## Checking against real subjects

`build_db.py` proves the pack is self-*consistent*, which is not the same as
being *right*: a subject and its reference can share a misunderstanding and
verify perfectly. `audit_corpus.py` catches that by comparing against real exam
subjects placed in `references/` (external material, gitignored). It checks five
things — replayed `| cat -e` transcripts from both the subject and its
`examples.txt`, program-vs-function and exact prototype, the allowed-functions
list, coverage in both directions, and **placement**: which exam each exercise
belongs to and at what level.

Placement is what keeps the levelling honest. `sort_int_tab` sat at level 1 of
the old flat ladder when the real pool puts it at exam 04 level 2; that class of
mistake is now a build-time disagreement rather than something to notice by eye.

It earned its keep immediately: `aff_a`, `aff_z`, `str_capitalizer`,
`ft_countdown`, `lcm` and `ft_atoi_base` were all confidently wrong until it ran.
If you have no corpus, the script says so and exits 0.

## Working on the engine

Run the scripts from the repository root, as modules (`python3 -m
engine.scripts.build_db`), not as files. The code passes 42's Python rules
(`flake8`, and `mypy` with the subject's flags) plus `mypy --strict`, and has
no module-level mutable state. One command checks all of it, then builds and
grades the whole pack:

```bash
make install   # once: the dev tools (flake8, mypy, ruff), via uv
make check     # lint, types, format, hidden state, build --check, selftest
make fmt       # the only target that rewrites files
```

CI runs `make check` on Python 3.10, the oldest version supported.

Good luck with your studies.
