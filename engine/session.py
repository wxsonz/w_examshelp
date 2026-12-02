"""Session names, and the history/ archive of each session's work.

See README.md (Archive and history).
"""

import datetime
import json
import os
import random
import shutil
from typing import Final

from engine.shared import SessionInfo, State

ADJECTIVES: Final = (
    "happy", "sleepy", "brave", "clever", "sunny", "cozy", "fuzzy", "swift",
    "gentle", "mighty", "cosmic", "golden", "noble", "dancing", "whistling",
    "sparkling", "velvet", "nimble", "playful", "bubbly",
)  # fmt: skip

ANIMALS: Final = (
    "sparrow", "panda", "otter", "fox", "koala", "penguin", "cat", "rabbit",
    "owl", "dolphin", "bear", "badger", "lynx", "falcon", "robin", "beaver",
    "squirrel", "hedgehog", "capybara", "raccoon",
)  # fmt: skip

SNACKS: Final = (
    "banana", "cookie", "mango", "coffee", "donut", "waffle", "berry",
    "pretzel", "biscuit", "muffin", "matcha", "hazelnut", "marshmallow",
    "pancake", "chocolat", "tapioca", "cupcake", "macaron", "caramel",
    "croissant",
)  # fmt: skip

INFO_FILE: Final = "session_info.json"


class SessionManager:
    """Copies the workspace into history/ and clears it."""

    def __init__(
        self,
        history_dir: str = "history",
        rendu_dir: str = "rendu",
        subjects_dir: str = "subjects",
    ) -> None:
        """Remember the three folders; create history/ if it is missing."""
        self.history_dir = history_dir
        self.rendu_dir = rendu_dir
        self.subjects_dir = subjects_dir
        os.makedirs(self.history_dir, exist_ok=True)

    @staticmethod
    def generate_cute_session_name() -> str:
        """Return a fresh name such as swift-panda-matcha."""
        adj = random.choice(ADJECTIVES)
        animal = random.choice(ANIMALS)
        snack = random.choice(SNACKS)
        return f"{adj}-{animal}-{snack}"

    def archive_session(
        self, session_name: str, state_data: State
    ) -> tuple[str, SessionInfo]:
        """Copy rendu/, subjects/ and the progress into history/<name>/.

        Returns the folder and the metadata written into it.
        """
        if not session_name:
            session_name = self.generate_cute_session_name()

        session_folder = os.path.join(self.history_dir, session_name)
        os.makedirs(session_folder, exist_ok=True)

        # 1. copy the student's code and the subjects
        archived_rendu = os.path.join(session_folder, "rendu")
        _copy_into(self.rendu_dir, archived_rendu)
        _copy_into(self.subjects_dir, os.path.join(session_folder, "subjects"))

        # 2. save the session's metadata
        track = state_data["current_track"]
        track_progress = state_data["progress"].get(track)
        completed = state_data["completed_exercises"]
        meta: SessionInfo = {
            "session_name": session_name,
            "archived_at": datetime.datetime.now().strftime(
                "%Y-%m-%d %H:%M:%S"
            ),
            "current_track": track,
            # Kept under the old key so archives from before exams existed
            # still list correctly; it now means "level within current_track".
            "current_level": track_progress["level"] if track_progress else 0,
            "completed_exercises": completed,
            "completed_count": len(completed),
            "archived_rendu_files": os.listdir(archived_rendu),
        }
        meta_path = os.path.join(session_folder, INFO_FILE)
        with open(meta_path, "w", encoding="utf-8") as f:
            json.dump(meta, f, indent=2)
        return session_folder, meta

    def clean_workspace(self) -> None:
        """Empty rendu/ and subjects/; history/ keeps the copies.

        Raises:
            OSError: something in the workspace could not be removed.
        """
        _empty(self.rendu_dir)
        _empty(self.subjects_dir)

    def list_saved_sessions(self) -> list[SessionInfo]:
        """Return every archived session, newest first.

        An archive whose session_info.json cannot be read is still listed,
        by its folder name, so it is never silently missing.
        """
        sessions: list[SessionInfo] = []
        if not os.path.exists(self.history_dir):
            return sessions

        for item in os.listdir(self.history_dir):
            info_file = os.path.join(self.history_dir, item, INFO_FILE)
            if os.path.isfile(info_file):
                sessions.append(_read_info(info_file, item))

        sessions.sort(key=lambda x: x.get("archived_at", ""), reverse=True)
        return sessions


def _read_info(path: str, folder_name: str) -> SessionInfo:
    """Return an archive's metadata, or only its name if it is unreadable."""
    try:
        with open(path, encoding="utf-8") as f:
            data = json.load(f)
    except (OSError, ValueError):
        return {"session_name": folder_name}
    if not isinstance(data, dict):
        return {"session_name": folder_name}
    # 1. the fields `history` shows, each only if it has the right type
    name = data.get("session_name")
    meta: SessionInfo = {
        "session_name": name if isinstance(name, str) else folder_name
    }
    archived_at = data.get("archived_at")
    if isinstance(archived_at, str):
        meta["archived_at"] = archived_at
    level = data.get("current_level")
    if isinstance(level, int):
        meta["current_level"] = level
    count = data.get("completed_count")
    if isinstance(count, int):
        meta["completed_count"] = count
    return meta


def _copy_into(source: str, destination: str) -> None:
    """Copy every file and folder in `source` into `destination`."""
    os.makedirs(destination, exist_ok=True)
    if not os.path.exists(source):
        return
    for item in os.listdir(source):
        s_path = os.path.join(source, item)
        d_path = os.path.join(destination, item)
        if os.path.isdir(s_path):
            shutil.copytree(s_path, d_path, dirs_exist_ok=True)
        elif os.path.isfile(s_path):
            shutil.copy2(s_path, d_path)


def _empty(directory: str) -> None:
    """Remove everything inside `directory`, keeping the folder itself."""
    if not os.path.exists(directory):
        return
    for item in os.listdir(directory):
        path = os.path.join(directory, item)
        if os.path.isdir(path):
            shutil.rmtree(path)
        else:
            os.remove(path)
