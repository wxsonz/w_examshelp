"""Grade a submission: copy, check, compile, run, compare bytes.

See README.md (What makes the grading trustworthy).
"""

import os
import shutil
import signal
import subprocess
import tempfile
from collections.abc import Mapping
from typing import Final

from engine.compiler import Compiler, check_allowed_functions, defines_main
from engine.hints import HintEngine
from engine.i18n import t
from engine.shared import Exercise, Grade, GradedTest, TestRecord

RUN_TIMEOUT: Final = 5

_SIGNAL_NAMES: Final[Mapping[int, str]] = {
    signal.SIGSEGV: "SIGSEGV (segmentation fault)",
    signal.SIGABRT: (
        "SIGABRT (abort -- often a double free or heap corruption)"
    ),
    signal.SIGFPE: "SIGFPE (arithmetic error -- often division by zero)",
    signal.SIGBUS: "SIGBUS (bad memory access)",
    signal.SIGILL: "SIGILL (illegal instruction)",
}


class Evaluator:
    """Compiles a submission and runs it against the exercise's tests.

    Every exercise in the pack ships expected output generated from a verified
    reference solution, so grading is a byte comparison. If an exercise
    somehow reaches here without assertable output, grading REFUSES rather
    than passing it -- the previous engine defaulted to `expected_stdout:
    None` and handed out "All tests passed" to an empty main().
    """

    def __init__(
        self, workspace_rendu: str = "rendu", lang: str = "en"
    ) -> None:
        """Grade what is in `workspace_rendu`, reporting in `lang`."""
        self.workspace_rendu = workspace_rendu
        self.lang = lang
        self.compiler = Compiler()

    def _fail(
        self, stage: str, key: str, args: dict[str, object] | None = None
    ) -> Grade:
        """Build a failed grade whose message the UI can re-render."""
        args = args or {}
        return {
            "ok": False,
            "stage": stage,
            "msg_key": key,
            "msg_args": args,
            "message": t(self.lang, key, **args),
        }

    def evaluate(self, exercise: Exercise) -> Grade:
        """Grade the student's files for `exercise`."""
        submission_dir = os.path.join(self.workspace_rendu, exercise["name"])
        expected_files = exercise["expected_files"]

        # 1. refuse an exercise that cannot tell right from wrong
        assertable = [
            test
            for test in exercise["tests"]
            if test.get("expected_stdout") is not None
        ]
        if not assertable:
            grade = self._fail(
                "unusable", "result.unusable", {"name": exercise["name"]}
            )
            grade["hints"] = [
                "This is a bug in the exercise pack, not in your code.",
                "Regenerate the database with:"
                " python3 -m engine.scripts.build_db",
            ]
            return grade

        # 2. every expected file must be there
        missing = [
            name
            for name in expected_files
            if not os.path.isfile(os.path.join(submission_dir, name))
        ]
        if missing:
            grade = self._fail(
                "files", "result.missing_files", {"files": ", ".join(missing)}
            )
            grade["hints"] = [
                f"Put your code in {os.path.abspath(submission_dir)}/",
                f"This exercise expects: {', '.join(expected_files)}",
            ]
            return grade

        # 3. grade a copy, in a folder that disappears afterwards
        with tempfile.TemporaryDirectory() as work_dir:
            return self._grade(exercise, submission_dir, assertable, work_dir)

    # ------------------------------------------------------------------ stages

    def _grade(
        self,
        exercise: Exercise,
        submission_dir: str,
        tests: list[GradedTest],
        work_dir: str,
    ) -> Grade:
        # 1. copy the submission into a private build folder
        build_dir = os.path.join(work_dir, "build")
        os.makedirs(build_dir)
        student_c_files = []
        for name in exercise["expected_files"]:
            destination = os.path.join(build_dir, os.path.basename(name))
            shutil.copyfile(os.path.join(submission_dir, name), destination)
            if name.endswith(".c"):
                student_c_files.append(destination)
        if not student_c_files:
            grade = self._fail("files", "result.no_c_file")
            grade["hints"] = ["At least one C source file is required."]
            return grade

        # 2. check the structure and the functions called
        problem = self._check_structure(exercise, student_c_files)
        if problem:
            return problem
        forbidden, advisory = self._check_functions(
            exercise, student_c_files, build_dir, work_dir
        )
        if forbidden:
            allowed_names = ", ".join(exercise["allowed_functions"]) or t(
                self.lang, "hint.none"
            )
            grade = self._fail(
                "forbidden",
                "result.forbidden",
                {"names": ", ".join(forbidden)},
            )
            grade["hints"] = [
                t(self.lang, "hint.allowed", names=allowed_names)
            ]
            return grade

        # 3. compile, with our harness for a function exercise
        sources = list(student_c_files)
        if exercise["harness"]:
            harness_path = os.path.join(build_dir, "__examshelp_main.c")
            with open(harness_path, "w", encoding="utf-8") as f:
                f.write(exercise["harness"])
            sources.append(harness_path)
        binary = os.path.join(work_dir, "submission")
        ok, log = self.compiler.compile(
            sources, binary, include_dirs=[build_dir]
        )
        if not ok:
            grade = self._fail("compile", "result.compile_failed")
            grade["compiler_log"] = _tidy_log(log, build_dir)
            grade["hints"] = HintEngine.get_compilation_hint(log, self.lang)
            grade["advisory"] = advisory
            return grade

        # 4. run every test and compare
        results = [
            _run_one(binary, test, i) for i, test in enumerate(tests, 1)
        ]
        passed = sum(1 for r in results if r["status"] == "pass")
        if passed == len(results):
            return {
                "ok": True,
                "stage": "passed",
                "msg_key": "result.all_passed",
                "msg_args": {"total": passed},
                "message": t(self.lang, "result.all_passed", total=passed),
                "results": results,
                "passed": passed,
                "total": len(results),
                "advisory": advisory,
                "compiler_log": _tidy_log(log, build_dir),
            }
        failed = [r for r in results if r["status"] != "pass"]
        grade = self._fail(
            "tests",
            "result.some_failed",
            {"failed": len(failed), "total": len(results)},
        )
        grade["results"] = results
        grade["passed"] = passed
        grade["total"] = len(results)
        grade["hints"] = self._failure_hints(failed, exercise)
        grade["advisory"] = advisory
        return grade

    def _check_structure(
        self, exercise: Exercise, student_c_files: list[str]
    ) -> Grade | None:
        """Refuse a main() in a function exercise; it would clash with ours."""
        if exercise["kind"] != "function":
            return None
        for path in student_c_files:
            with open(path, encoding="utf-8", errors="replace") as f:
                source = f.read()
            if defines_main(source):
                grade = self._fail(
                    "structure",
                    "result.has_main",
                    {"file": os.path.basename(path)},
                )
                grade["hints"] = [
                    t(self.lang, "hint.compile.multiple_main"),
                    t(
                        self.lang,
                        "hint.function_only",
                        prototype=exercise["prototype"],
                    ),
                ]
                return grade
        return None

    def _check_functions(
        self,
        exercise: Exercise,
        student_c_files: list[str],
        build_dir: str,
        work_dir: str,
    ) -> tuple[list[str], list[str]]:
        """Inspect only the student's own objects, never the harness."""
        symbols: set[str] = set()
        for index, path in enumerate(student_c_files):
            object_path = os.path.join(work_dir, f"student{index}.o")
            ok, _ = self.compiler.compile_object(
                path, object_path, include_dirs=[build_dir]
            )
            if not ok:
                return [], []  # let the real compile stage report the error
            found = self.compiler.undefined_symbols(object_path)
            if found is None:
                return [], []
            symbols |= found

        return check_allowed_functions(symbols, exercise["allowed_functions"])

    def _failure_hints(
        self, failed: list[TestRecord], exercise: Exercise
    ) -> list[str]:
        """Return advice for the first failure, then the exercise's notes."""
        hints = []
        first = failed[0]
        if first["status"] == "timeout":
            hints.append(t(self.lang, "hint.run.timeout"))
        elif first["status"] == "crash":
            hints.extend(
                HintEngine.get_runtime_hint(first["detail"], self.lang)
            )
        else:
            hints.extend(
                HintEngine.get_mismatch_hint(
                    first["got"], first["expected"], self.lang
                )
            )
        for hint in exercise["hints"]:
            if hint not in hints:
                hints.append(hint)
        return hints


def _run_one(binary: str, test: GradedTest, index: int) -> TestRecord:
    """Run the binary on one test and say how it went."""
    record: TestRecord = {
        "index": index,
        "argv": test["argv"],
        "stdin": test["stdin"],
        "note": test["note"],
        "expected": test["expected_stdout"],
    }
    try:
        proc = subprocess.run(
            [binary, *test["argv"]],
            input=test["stdin"],
            capture_output=True,
            text=True,
            timeout=RUN_TIMEOUT,
        )
    except subprocess.TimeoutExpired:
        record["status"] = "timeout"
        record["got"] = ""
        record["stderr"] = ""
        record["detail"] = f"still running after {RUN_TIMEOUT}s"
        return record

    record["got"] = proc.stdout
    record["stderr"] = proc.stderr.strip()

    if proc.returncode < 0:
        crash = -proc.returncode
        record["status"] = "crash"
        record["detail"] = _SIGNAL_NAMES.get(
            crash, f"killed by signal {crash}"
        )
        return record

    if proc.returncode != 0:
        record["status"] = "crash"
        record["detail"] = f"exited with status {proc.returncode}"
        return record

    record["status"] = (
        "pass" if proc.stdout == test["expected_stdout"] else "fail"
    )
    return record


def _tidy_log(log: str, build_dir: str) -> str:
    """Strip the temporary build path so errors read as plain filenames."""
    if not log:
        return ""
    return log.replace(build_dir + os.sep, "").replace(build_dir, "")
