"""The student's progress: which exam, which level, what is solved.

StateManager is the only writer of .examshelp_state.json. See README.md
(Exams, not one long ladder).
"""

import difflib
import json
import os
import random
from typing import Any, Final

from engine import database
from engine.i18n import resolve_language
from engine.session import SessionManager
from engine.shared import (
    Database,
    Exercise,
    ExamshelpError,
    Progress,
    SessionInfo,
    State,
    Track,
    TrackProgress,
    TrackRow,
)
from engine.tracks import DEFAULT_TRACK, TRACKS, resolve_track

ENGINE_DIR: Final = os.path.dirname(os.path.abspath(__file__))
ROOT_DIR: Final = os.path.dirname(ENGINE_DIR)
STATE_FILE: Final = os.path.join(ROOT_DIR, ".examshelp_state.json")


class StateManager:
    """Owns the progress and the workspace folders, and keeps both in step."""

    def __init__(
        self,
        workspace_subjects: str | None = None,
        workspace_rendu: str | None = None,
        state_file: str | None = None,
        history_dir: str | None = None,
    ) -> None:
        """Load the database and the progress, then repair what is missing.

        Raises:
            ExamshelpError: the state file or the database is unreadable.
        """
        # The three locations are overridable by environment variable so a
        # test run cannot clobber real progress, and so a user can relocate
        # their workspace without moving the install.
        self.workspace_subjects = (
            workspace_subjects
            or os.environ.get("EXAMSHELP_SUBJECTS")
            or os.path.join(ROOT_DIR, "subjects")
        )
        self.workspace_rendu = (
            workspace_rendu
            or os.environ.get("EXAMSHELP_RENDU")
            or os.path.join(ROOT_DIR, "rendu")
        )
        self.state_file = (
            state_file or os.environ.get("EXAMSHELP_STATE") or STATE_FILE
        )
        self.session_mgr = SessionManager(
            history_dir=(
                history_dir
                or os.environ.get("EXAMSHELP_HISTORY")
                or os.path.join(ROOT_DIR, "history")
            ),
            rendu_dir=self.workspace_rendu,
            subjects_dir=self.workspace_subjects,
        )

        self.db: Database = database.load()
        self.state = self._load_state()

        self.health_check()

    def has_exercises(self) -> bool:
        """Say whether the database holds any exercise at all."""
        return bool(self.db["exercises"])

    def _load_state(self) -> State:
        """Read the state file, or start fresh if there is none."""
        fresh = _new_state()
        if not os.path.exists(self.state_file):
            return fresh
        try:
            with open(self.state_file, encoding="utf-8") as f:
                data = json.load(f)
        except ValueError as error:
            raise ExamshelpError(
                f"{self.state_file}: not valid JSON ({error}); fix it, or"
                " delete it to start over"
            ) from error
        if not isinstance(data, dict):
            raise ExamshelpError(
                f"{self.state_file}: not a progress file; fix it, or delete"
                " it to start over"
            )
        return _parse_state(data, fresh)

    # ------------------------------------------------------------- the tracks

    def _track_index(self) -> dict[str, Track]:
        return self.db["tracks"]

    def available_tracks(self) -> list[str]:
        """Return the track ids the database holds, in ladder order."""
        return [track for track in TRACKS if track in self._track_index()]

    def get_current_track(self) -> str:
        """Return the track being practised."""
        track = self.state["current_track"]
        if track in self._track_index():
            return track
        available = self.available_tracks()
        return available[0] if available else DEFAULT_TRACK

    def set_current_track(self, value: str) -> str | None:
        """Switch exam. Accepts `02`, `exam_02`, `exam 02`, `extra`.

        Returns the track id, or None if it is not one we have.
        """
        track = resolve_track(value)
        if track is None or track not in self._track_index():
            return None
        self.state["current_track"] = track
        self._track_progress(track)
        self.save_state()
        self._sync_current_subject()
        return track

    def track_levels(self, track: str) -> dict[str, list[str]]:
        """Return a track's exercise names by level ("0", "1", ...)."""
        entry = self._track_index().get(track)
        return entry["levels"] if entry else {}

    def track_total_levels(self, track: str) -> int:
        """Return how many levels a track has."""
        entry = self._track_index().get(track)
        return entry["total_levels"] if entry else 0

    def track_exercise_names(self, track: str) -> set[str]:
        """Return every exercise in a track, deduplicated across levels."""
        names: set[str] = set()
        for level_names in self.track_levels(track).values():
            names.update(level_names)
        return names

    def exercises_at(self, track: str, level: int | str) -> list[Exercise]:
        """Return the exercises at one level of a track."""
        catalogue = self.db["exercises"]
        return [
            catalogue[name]
            for name in self.track_levels(track).get(str(level), [])
            if name in catalogue
        ]

    def _track_progress(self, track: str) -> TrackProgress:
        """Return this track's {level, active}, created on demand."""
        progress = self.state["progress"]
        entry = progress.get(track)
        if entry is None:
            entry = {
                "level": self.first_unfinished_level(track),
                "active": None,
            }
            progress[track] = entry
        top = max(self.track_total_levels(track) - 1, 0)
        entry["level"] = min(max(entry["level"], 0), top)
        return entry

    def first_unfinished_level(self, track: str) -> int:
        """Return the lowest level still holding something unsolved."""
        completed = set(self.state["completed_exercises"])
        levels = self.track_levels(track)
        for key in sorted(levels, key=int):
            if any(name not in completed for name in levels[key]):
                return int(key)
        return max(self.track_total_levels(track) - 1, 0)

    def track_summary(self) -> list[TrackRow]:
        """Return per-track progress for `exam`. Does not change state."""
        completed = set(self.state["completed_exercises"])
        current = self.get_current_track()
        rows: list[TrackRow] = []
        for track in self.available_tracks():
            names = self.track_exercise_names(track)
            entry = self.state["progress"].get(track)
            if entry is None:
                level = self.first_unfinished_level(track)
            else:
                level = entry["level"]
            rows.append(
                {
                    "track": track,
                    "source": self._track_index()[track]["source"],
                    "level": level,
                    "total_levels": self.track_total_levels(track),
                    "done": len(names & completed),
                    "total": len(names),
                    "current": track == current,
                }
            )
        return rows

    def reset_all_progress(self) -> None:
        """Reset all progress, this session's and overall, to nothing."""
        first = (self.available_tracks() or [DEFAULT_TRACK])[0]
        self.state["current_track"] = first
        self.state["progress"] = {}
        self.state["completed_exercises"] = []
        self.state["session_completed"] = []
        self.state["total_completions"] = 0
        self.state["session_name"] = (
            SessionManager.generate_cute_session_name()
        )
        self.save_state()
        self.session_mgr.clean_workspace()
        self._select_random_exercise_for_level()
        self.save_state()
        self._sync_current_subject()

    def health_check(self) -> None:
        """Create the workspace and make sure an exercise is current."""
        os.makedirs(self.workspace_subjects, exist_ok=True)
        os.makedirs(self.workspace_rendu, exist_ok=True)

        self.state["current_track"] = self.get_current_track()
        self._track_progress(self.state["current_track"])

        if not self.get_current_exercise():
            self._select_random_exercise_for_level()

        self.save_state()
        self._sync_current_subject()

    def save_state(self) -> None:
        """Write the state file; a crash mid-write leaves the old one."""
        temporary = f"{self.state_file}.tmp"
        with open(temporary, "w", encoding="utf-8") as f:
            json.dump(self.state, f, indent=2)
        os.replace(temporary, self.state_file)

    def get_session_name(self) -> str:
        """Return this session's name."""
        return self.state["session_name"]

    def get_language(self) -> str:
        """Return the interface language code."""
        return self.state["language"]

    def set_language(self, lang: str) -> str | None:
        """Switch language and rewrite subjects/. Returns the code, or None.

        Accepts aliases, so `thai` and `english` work as well as `th` and
        `en`.
        """
        code = resolve_language(lang)
        if not code:
            return None
        self.state["language"] = code
        self.save_state()
        self._sync_current_subject()
        return code

    def get_level(self, track: str) -> int:
        """Return the student's level in a track."""
        return self._track_progress(track)["level"]

    def get_active_name(self, track: str) -> str | None:
        """Return the name of the current exercise in a track, if any."""
        return self._track_progress(track)["active"]

    def get_current_level(self) -> int:
        """Return the student's level in the current track."""
        return self.get_level(self.get_current_track())

    def get_current_exercise(self) -> Exercise | None:
        """Return the exercise being worked on, choosing one if needed."""
        track = self.get_current_track()
        entry = self._track_progress(track)
        level_exs = self.exercises_at(track, entry["level"])
        if not level_exs:
            return None

        active = entry["active"]
        if active:
            for ex in level_exs:
                if ex["name"] == active:
                    return ex

        return self._select_random_exercise_for_level()

    def _select_random_exercise_for_level(self) -> Exercise | None:
        track = self.get_current_track()
        entry = self._track_progress(track)
        level_exs = self.exercises_at(track, entry["level"])
        if not level_exs:
            entry["active"] = None
            return None

        completed = set(self.state["completed_exercises"])
        uncompleted = [ex for ex in level_exs if ex["name"] not in completed]

        chosen = random.choice(uncompleted or level_exs)
        entry["active"] = chosen["name"]
        return chosen

    # ------------------------------------------------------- jumping straight

    def exercise_names(self) -> list[str]:
        """Return every exercise name, sorted."""
        return sorted(self.db["exercises"])

    def match_exercise(
        self, target: str | None
    ) -> tuple[str | None, list[str], str]:
        """Resolve what was typed to one exercise name.

        Returns (name, candidates, kind). A name means we know what was meant.
        Otherwise `kind` says why we do not, and the two reasons want
        different wording: "ambiguous" is a fragment that fits several
        exercises and the fix is to type more, while "similar" is a typo and
        the fix is to pick one of the guesses.

        An unambiguous fragment counts as a match, so `fizz` finds fizzbuzz
        and nobody has to type ft_list_push_front in full.
        """
        needle = (target or "").strip().lower()
        if not needle:
            return None, [], "empty"

        names = self.exercise_names()
        for name in names:
            if name.lower() == needle:
                return name, [], "exact"

        contains = [name for name in names if needle in name.lower()]
        if len(contains) == 1:
            return contains[0], [], "fragment"
        if contains:
            return None, contains, "ambiguous"

        # Nothing contains it, so this is a typo rather than an abbreviation.
        # difflib ranks by whole-string similarity, which is the right
        # question once substring matching has already come up empty.
        guesses = difflib.get_close_matches(needle, names, n=3, cutoff=0.5)
        return None, guesses, "similar"

    def jump_to_exercise(self, name: str) -> Exercise | None:
        """Make `name` current, moving track and level as far as it takes.

        Returns the exercise, or None if there is no such name. An exercise
        that appears in several exams is reached through the current one
        where possible, so jumping does not silently move you off the exam
        you are on.
        """
        exercise = self.db["exercises"].get(name)
        if not exercise:
            return None

        exams = exercise["exams"]
        track: str | None = self.get_current_track()
        if track not in exams:
            track = next((t for t in TRACKS if t in exams), None)
        if track is None:
            return None

        self.state["current_track"] = track
        entry = self._track_progress(track)
        entry["level"] = exams[track]
        entry["active"] = name
        self.save_state()
        self._sync_current_subject()
        return exercise

    def complete_current_exercise(self) -> None:
        """Count the current exercise as solved and move on."""
        ex = self.get_current_exercise()
        if ex:
            if ex["name"] not in self.state["completed_exercises"]:
                self.state["completed_exercises"].append(ex["name"])
            self.state["session_completed"].append(ex["name"])
            self.state["total_completions"] += 1

        self._advance_exercise()

    def skip_current_exercise(self) -> tuple[str, Exercise | None]:
        """Move on without solving. Returns (old name, new exercise)."""
        ex = self.get_current_exercise()
        old_name = ex["name"] if ex else "unknown"
        self._advance_exercise()
        new_ex = self.get_current_exercise()
        return old_name, new_ex

    def _advance_exercise(self) -> None:
        track = self.get_current_track()
        entry = self._track_progress(track)
        level_exs = self.exercises_at(track, entry["level"])
        completed = set(self.state["completed_exercises"])

        uncompleted = [ex for ex in level_exs if ex["name"] not in completed]
        current = entry["active"]
        different = [ex for ex in uncompleted if ex["name"] != current]

        if different:
            entry["active"] = random.choice(different)["name"]
        elif uncompleted:
            entry["active"] = uncompleted[0]["name"]
        # The ceiling is per-exam: exam_01 has eight levels, exam_04 has four.
        elif entry["level"] + 1 < self.track_total_levels(track):
            entry["level"] += 1
            self._select_random_exercise_for_level()
        elif level_exs:
            entry["active"] = random.choice(level_exs)["name"]

        self.save_state()
        self._sync_current_subject()

    def workspace_has_code(self) -> bool:
        """Say whether rendu/ holds anything worth archiving."""
        for _, _, files in os.walk(self.workspace_rendu):
            if files:
                return True
        return False

    def archive_current_session(
        self, clean_workspace: bool = False
    ) -> tuple[str | None, SessionInfo]:
        """Snapshot rendu/ and subjects/ into history/.

        clean_workspace defaults to False: quitting used to delete the
        student's work from rendu/, which is a nasty surprise if you exit
        mid-exercise just to look something up. `reset` still clears it,
        deliberately.
        """
        current_name = self.get_session_name()
        if not self.workspace_has_code():
            return None, {"session_name": current_name}

        folder, meta = self.session_mgr.archive_session(
            current_name, self.state
        )

        if clean_workspace:
            self.session_mgr.clean_workspace()

        self.state["session_archived"] = True
        self.state["session_name"] = (
            SessionManager.generate_cute_session_name()
        )
        self.state["session_completed"] = []
        self.save_state()

        return folder, meta

    def _sync_current_subject(self) -> None:
        """Write the current subject to subjects/ in both languages."""
        os.makedirs(self.workspace_subjects, exist_ok=True)
        ex = self.get_current_exercise()
        if not ex:
            return

        fallback = f"Assignment name : {ex['name']}\n"
        texts = {
            "en": ex["subject"] or fallback,
            "th": ex["subject_th"] or ex["subject"] or fallback,
        }
        for lang, text in texts.items():
            for filename in (
                f"subject_{ex['name']}.{lang}.txt",
                f"subject.{lang}.txt",
            ):
                path = os.path.join(self.workspace_subjects, filename)
                with open(path, "w", encoding="utf-8") as f:
                    f.write(text)

    def get_progress_data(self) -> Progress:
        """Return what the dashboard shows."""
        track = self.get_current_track()
        return {
            "session_name": self.get_session_name(),
            "track": track,
            "current_level": self.get_current_level(),
            "total_levels": self.track_total_levels(track),
            "session_completed_count": len(self.state["session_completed"]),
            "total_completions": self.state["total_completions"],
            "total_count": self.db["total_exercises"],
            "language": self.get_language(),
            "current_exercise": self.get_current_exercise(),
        }


def _new_state() -> State:
    """Return the progress of somebody who has never run ExamsHelp."""
    return {
        "session_name": SessionManager.generate_cute_session_name(),
        "session_archived": False,
        "current_track": DEFAULT_TRACK,
        "progress": {},
        "completed_exercises": [],
        "session_completed": [],
        "total_completions": 0,
        "language": "en",
    }


def _parse_state(data: dict[str, Any], fresh: State) -> State:
    """Build a State from a loaded state file, keeping what is well-formed.

    A field with the wrong type falls back to `fresh`. Files from before the
    exams existed carry an integer `current_level`; it is dropped, because
    level numbers changed meaning when the pack stopped being one flat
    ladder, and each track's level is recomputed from the completed names.
    """
    # 1. the plain fields
    state = fresh
    name = data.get("session_name")
    track = data.get("current_track")
    language = data.get("language")
    completed = _strings(data.get("completed_exercises"))
    state["completed_exercises"] = completed
    if isinstance(track, str) and resolve_track(track) is not None:
        state["current_track"] = track
    if isinstance(language, str):
        state["language"] = language
    total = data.get("total_completions")
    if not isinstance(total, int):
        total = len(completed)
    state["total_completions"] = total

    # 2. each track's progress
    progress = data.get("progress")
    if isinstance(progress, dict):
        for key, entry in progress.items():
            if isinstance(entry, dict):
                state["progress"][key] = _parse_progress(entry)

    # 3. a new session starts when the last one was archived
    if data.get("session_archived") or not name or not isinstance(name, str):
        for entry in state["progress"].values():
            entry["active"] = None
    else:
        state["session_name"] = name
        state["session_completed"] = _strings(data.get("session_completed"))
    return state


def _parse_progress(entry: dict[str, Any]) -> TrackProgress:
    """Return one track's progress; a bad level becomes 0."""
    level = entry.get("level")
    active = entry.get("active")
    return {
        "level": level if isinstance(level, int) and level >= 0 else 0,
        "active": active if isinstance(active, str) else None,
    }


def _strings(value: object) -> list[str]:
    """Return the strings in a loaded list, or [] if it is not one."""
    if not isinstance(value, list):
        return []
    return [item for item in value if isinstance(item, str)]
