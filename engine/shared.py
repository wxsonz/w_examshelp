"""Shapes that cross folders: the pack, the database, the state, a grade.

Everything here is a TypedDict over the JSON the program reads and writes, so
mypy checks every key while the files on disk keep their exact format. The
error type every folder raises for bad input lives here too.
"""

from typing import NoReturn, TypedDict


class ExamshelpError(Exception):
    """Bad input the user can fix: a broken file, a malformed exercise."""


def assert_never(value: NoReturn) -> NoReturn:
    """Fail on a case a `match` should have handled (typing's is 3.11+)."""
    raise AssertionError(f"unhandled case: {value!r}")


# -- the pack (engine/exercises/, read by engine/pack) ------------------------


class PackTest(TypedDict):
    """One test as the pack declares it: inputs only, no expected output."""

    argv: list[str]
    stdin: str
    note: str


class PackExercise(TypedDict):
    """One exercise as spec.ex() returns it."""

    name: str
    exams: dict[str, int]
    source: str
    kind: str
    files: list[str]
    allowed: list[str]
    prototype: str | None
    subject: str
    subject_th: str
    reference: dict[str, str] | str
    harness: str | None
    hints: list[str]
    stub: str | None
    tests: list[PackTest]


# -- the built database (engine/config/, read by engine/database) ------------


class GradedTest(PackTest):
    """A test with the output the reference solution printed for it."""

    expected_stdout: str


class Exercise(TypedDict):
    """One exercise as the grader and the shell see it."""

    id: str
    name: str
    exams: dict[str, int]
    source: str
    kind: str
    expected_files: list[str]
    allowed_functions: list[str]
    prototype: str | None
    subject: str
    subject_th: str
    hints: list[str]
    harness: str | None
    tests: list[GradedTest]


class Track(TypedDict):
    """Where each exercise sits in one track, level by level."""

    source: str
    total_levels: int
    levels: dict[str, list[str]]


class _DatabaseCore(TypedDict):
    total_exercises: int
    total_tests: int
    tracks: dict[str, Track]
    exercises: dict[str, Exercise]


class Database(_DatabaseCore, total=False):
    """The whole database; a built one also says who generated it."""

    generated_by: str
    warning: str


# -- the student's progress (.examshelp_state.json, owned by engine/state) ---


class TrackProgress(TypedDict):
    """Where the student is in one track."""

    level: int
    active: str | None


class State(TypedDict):
    """Everything the state file holds."""

    session_name: str
    session_archived: bool
    current_track: str
    progress: dict[str, TrackProgress]
    completed_exercises: list[str]
    session_completed: list[str]
    total_completions: int
    language: str


class SessionInfo(TypedDict, total=False):
    """An archived session's session_info.json; old archives lack keys."""

    session_name: str
    archived_at: str
    current_track: str
    current_level: int
    completed_exercises: list[str]
    completed_count: int
    archived_rendu_files: list[str]


class TrackRow(TypedDict):
    """One line of the `exam` command."""

    track: str
    source: str
    level: int
    total_levels: int
    done: int
    total: int
    current: bool


class Progress(TypedDict):
    """What the dashboard shows."""

    session_name: str
    track: str
    current_level: int
    total_levels: int
    session_completed_count: int
    total_completions: int
    total_count: int
    language: str
    current_exercise: Exercise | None


# -- a grade (made by engine/evaluator, shown by engine/ui) ------------------


class TestRecord(TypedDict, total=False):
    """How one test went. `status` is pass, fail, timeout or crash."""

    index: int
    argv: list[str]
    stdin: str
    note: str
    expected: str
    status: str
    got: str
    stderr: str
    detail: str


class Grade(TypedDict, total=False):
    """The grader's verdict; which keys are set depends on the stage."""

    ok: bool
    stage: str
    msg_key: str
    msg_args: dict[str, object]
    message: str
    hints: list[str]
    results: list[TestRecord]
    passed: int
    total: int
    advisory: list[str]
    compiler_log: str
