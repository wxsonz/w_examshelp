"""The shell: read a command, run it, show the result.

Run `./examshelp` for the interactive shell, or `./examshelp <command>` for a
single command. This is the only place that prints errors; see README.md.
"""

import argparse
import sys
from collections.abc import Callable, Mapping
from typing import Final

from engine import update
from engine.evaluator import Evaluator
from engine.i18n import LANGUAGES, accepted_languages, t, track_name
from engine.shared import ExamshelpError
from engine.state import StateManager
from engine.tracks import accepted_tracks, resolve_track
from engine.ui.ansi import DIM, RESET, YELLOW
from engine.ui.terminal import TerminalUI
from engine.version import VERSION

COMMANDS: Final = (
    "status",
    "subject",
    "hint",
    "grademe",
    "skip",
    "list",
    "exam",
    "examselect",
    "lang",
    "archive",
    "history",
    "reset",
    "version",
    "help",
    "exit",
)


Command = Callable[[str | None], None]


class Shell:
    """One ExamsHelp session: the state, the grader and the screen."""

    def __init__(self) -> None:
        """Load the progress and look for a newer version in the background.

        Raises:
            ExamshelpError: the state file or the database is unreadable.
        """
        self.state = StateManager()
        lang = self.state.get_language()
        self.ui = TerminalUI(lang=lang)
        self.evaluator = Evaluator(self.state.workspace_rendu, lang=lang)
        # What we heard last time; this start refreshes it for the next one.
        self.newer_version = update.pending(self.state.state_file)
        update.refresh_later(self.state.state_file)
        self.commands: Mapping[str, Command] = {
            "status": self.cmd_status,
            "subject": self.cmd_subject,
            "hint": self.cmd_hint,
            "grademe": self.cmd_grademe,
            "skip": self.cmd_skip,
            "list": self.cmd_list,
            "exam": self.cmd_exam,
            "examselect": self.cmd_examselect,
            "lang": self.cmd_lang,
            "archive": self.cmd_archive,
            "history": self.cmd_history,
            "reset": self.cmd_reset,
            "version": self.cmd_version,
            "help": self.cmd_help,
        }

    def tr(self, key: str, **kwargs: object) -> str:
        """Return a message in the current language."""
        return t(self.ui.lang, key, **kwargs)

    # ------------------------------------------------------------- commands

    def cmd_status(self, _args: str | None = None) -> None:
        """Show the dashboard."""
        self.ui.display_status(self.state.get_progress_data())

    def cmd_subject(self, _args: str | None = None) -> None:
        """Show the current subject."""
        self.ui.display_subject(
            self.state.get_current_exercise(), self.state.get_current_track()
        )

    def cmd_hint(self, _args: str | None = None) -> None:
        """Show advice for the current exercise."""
        self.ui.display_hints(self.state.get_current_exercise())

    def cmd_grademe(self, _args: str | None = None) -> None:
        """Grade the current exercise; move on if it passes."""
        exercise = self.state.get_current_exercise()
        if not exercise:
            self.ui.err(self.tr("shell.no_exercise"))
            return
        files = ", ".join(exercise["expected_files"])
        self.ui.info(
            self.tr("grade.running", name=exercise["name"], files=files)
        )
        result = self.evaluator.evaluate(exercise)
        self.ui.display_eval_result(result, exercise)
        if result.get("ok"):
            self.state.complete_current_exercise()
            following = self.state.get_current_exercise()
            if following:
                self.ui.ok(
                    "  " + self.tr("grade.next_up", name=following["name"])
                )

    def cmd_skip(self, _args: str | None = None) -> None:
        """Move to another exercise without solving this one."""
        old_name, new_exercise = self.state.skip_current_exercise()
        track = self.state.get_current_track()
        self.ui.display_skip(old_name, new_exercise, track)
        # Skipping is how you go looking for a different problem, so show it
        # rather than making the reader type `subject` every single time.
        if new_exercise:
            self.ui.display_subject(new_exercise, track)

    def cmd_list(self, args: str | None = None) -> None:
        """Show the ladder of one track, or of all of them."""
        target = (args or "").strip()
        if target.lower() in ("all", "*"):
            tracks = self.state.available_tracks()
        elif target:
            track = self._resolve_track(target)
            if not track:
                return
            tracks = [track]
        else:
            tracks = [self.state.get_current_track()]
        self.ui.display_exercise_list(self.state, tracks)

    def cmd_exam(self, args: str | None = None) -> None:
        """List the exams, or switch to one."""
        target = (args or "").strip()
        if not target:
            self.ui.display_exams(self.state.track_summary())
            self.ui.dim(
                "  "
                + self.tr(
                    "exam.current",
                    track=track_name(
                        self.ui.lang, self.state.get_current_track()
                    ),
                )
            )
            return

        track = self.state.set_current_track(target)
        if not track:
            self.ui.err(
                self.tr(
                    "exam.unknown", name=target, accepted=accepted_tracks()
                )
            )
            return
        self.ui.ok(
            "  "
            + self.tr(
                "exam.set",
                track=track_name(self.ui.lang, track),
                level=self.state.get_level(track),
            )
        )
        self.cmd_subject()

    def cmd_examselect(self, args: str | None = None) -> None:
        """Jump straight to an exercise by name."""
        target = (args or "").strip()
        if not target:
            self.ui.display_exercise_list(
                self.state, self.state.available_tracks()
            )
            self.ui.dim("  " + self.tr("select.hint"))
            return

        name, candidates, kind = self.state.match_exercise(target)
        if not name:
            if not candidates:
                self.ui.err(self.tr("select.unknown", name=target))
            else:
                key = (
                    "select.ambiguous"
                    if kind == "ambiguous"
                    else "select.did_you_mean"
                )
                self.ui.err(
                    self.tr(
                        key, name=target, suggestions=", ".join(candidates)
                    )
                )
            return

        exercise = self.state.jump_to_exercise(name)
        if exercise is None:
            self.ui.err(self.tr("select.unknown", name=target))
            return
        track = self.state.get_current_track()
        self.ui.ok(
            "  "
            + self.tr(
                "select.jumped",
                name=exercise["name"],
                track=track_name(self.ui.lang, track),
                level=self.state.get_level(track),
            )
        )
        self.cmd_subject()

    def _resolve_track(self, target: str) -> str | None:
        """Resolve a track argument, reporting the failure to the user."""
        track = resolve_track(target)
        if track is None or track not in self.state.available_tracks():
            self.ui.err(
                self.tr(
                    "exam.unknown", name=target, accepted=accepted_tracks()
                )
            )
            return None
        return track

    def cmd_lang(self, args: str | None = None) -> None:
        """Show the language, or switch it."""
        target = (args or "").strip().lower()
        if not target:
            self.ui.info(self.tr("shell.lang_current", lang=self.ui.lang))
            return
        code = self.state.set_language(target)
        if not code:
            self.ui.err(
                self.tr(
                    "shell.lang_unknown",
                    lang=target,
                    accepted=accepted_languages(),
                )
            )
            return

        self.ui.lang = code
        self.evaluator.lang = code
        entry = LANGUAGES[code]
        self.ui.ok(
            "  "
            + self.tr("shell.lang_set", flag=entry["flag"], name=entry["name"])
        )
        self.cmd_subject()

    def cmd_archive(self, _args: str | None = None) -> None:
        """Copy this session's work into history/."""
        folder, meta = self.state.archive_current_session(
            clean_workspace=False
        )
        self.ui.display_archive(meta["session_name"], folder, cleaned=False)

    def cmd_history(self, _args: str | None = None) -> None:
        """List the archived sessions."""
        sessions = self.state.session_mgr.list_saved_sessions()
        self.ui.display_sessions_history(sessions)

    def cmd_reset(self, _args: str | None = None) -> None:
        """Wipe all progress, after asking."""
        if not self._confirm(self.tr("shell.confirm_reset")):
            self.ui.dim("  " + self.tr("shell.cancelled"))
            return
        self.state.reset_all_progress()
        self.ui.display_reset(
            self.state.get_current_exercise(), self.state.get_current_track()
        )

    def cmd_version(self, _args: str | None = None) -> None:
        """Check for a newer version; typed by hand, so it may wait."""
        latest = update.check_now(self.state.state_file)
        if latest is None:
            self.ui.dim("  " + self.tr("update.unknown", current=VERSION))
        elif update.is_newer(latest):
            self.newer_version = latest
            available = self.tr(
                "update.available", latest=latest, current=VERSION
            )
            self.ui.warn("  " + available)
            self.ui.dim("  " + self.tr("update.how"))
        else:
            self.ui.ok("  " + self.tr("update.current", current=VERSION))

    def cmd_help(self, _args: str | None = None) -> None:
        """List the commands."""
        self.ui.display_help()

    def _confirm(self, question: str) -> bool:
        """Ask outside the buffered view -- the answer has to be live."""
        try:
            answer = input(f"{YELLOW}{question}{RESET} [y/N] ").strip().lower()
        except (KeyboardInterrupt, EOFError):
            print()
            return False
        return answer in ("y", "yes")

    # ---------------------------------------------------------------- loops

    def dispatch(self, name: str, args: str | None = None) -> bool:
        """Run one command; return False if there is no such command.

        The fault boundary of one command: an error the user can fix is
        shown, and the shell carries on.
        """
        handler = self.commands.get(name)
        if handler is None:
            return False
        try:
            handler(args)
        except (ExamshelpError, OSError) as error:
            self.ui.err(f"error: {error}")
        return True

    def run_interactive(self) -> None:
        """Read and run commands until exit, Ctrl-D or Ctrl-C."""
        self.ui.print_banner(
            self.state.db.get("total_exercises"),
            self.state.db.get("total_tests"),
            newer_version=self.newer_version,
        )
        self.ui.emit()
        self.cmd_status()
        self.ui.dim("  " + self.tr("shell.help_hint"))
        self.ui.flush()

        while True:
            try:
                raw = input(
                    self.ui.prompt(self.state.get_session_name())
                ).strip()
            except (KeyboardInterrupt, EOFError):
                print()
                self._quit()
                return

            if not raw:
                continue

            name, _, args = raw.partition(" ")
            name = name.lower()

            if name in ("exit", "quit", "q"):
                self._quit()
                return

            if not self.dispatch(name, args):
                self.ui.err(self.tr("shell.unknown_command", name=name))
            self.ui.flush()

    def _quit(self) -> None:
        folder, meta = self.state.archive_current_session(
            clean_workspace=False
        )
        self.ui.display_archive(meta["session_name"], folder, cleaned=False)
        self.ui.info(self.tr("shell.goodbye"))
        self.ui.flush()


def main(argv: list[str] | None = None) -> int:
    """Run once, interactively or for one command; return the exit code."""
    parser = argparse.ArgumentParser(
        description="ExamsHelp -- practice harness for the 42 exams."
    )
    parser.add_argument(
        "command", nargs="?", choices=COMMANDS, help="run one command and exit"
    )
    parser.add_argument(
        "argument", nargs="?", help="argument for that command"
    )
    args = parser.parse_args(argv)

    try:
        shell = Shell()
    except (ExamshelpError, OSError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    if not shell.state.has_exercises():
        print(shell.tr("shell.no_db"), file=sys.stderr)
        print(f"{DIM}  {shell.tr('shell.build_db')}{RESET}", file=sys.stderr)
        return 1

    if args.command in ("exit", "quit"):
        return 0

    if args.command:
        shell.dispatch(args.command, args.argument)
        shell.ui.flush()
        return 0

    shell.run_interactive()
    return 0
