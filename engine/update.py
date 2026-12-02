"""Is this copy of ExamsHelp behind the published one?

The check is deliberately timid. It reads one small file over HTTPS, at most
once a day, on a background thread, and every failure is silent. A machine with
no network must not pay for this at startup, and a practice harness has no
business complaining that GitHub was unreachable.

Nothing in the UI ever waits on it: the answer is cached in its own small file
and shown on the *next* start. `version` is the one exception -- somebody who
types it is asking to wait, so that path checks synchronously.

The cache is a separate file rather than a corner of the state file on purpose:
the background thread would otherwise be writing the same JSON the main thread
saves progress into, and the loser of that race is the student's progress.
"""

import http.client
import json
import os
import re
import threading
import time
import urllib.request
from typing import Final

from engine.version import VERSION

SOURCE_URL: Final = (
    "https://raw.githubusercontent.com/wxsonz/w_examshelp/main"
    "/engine/version.py"
)
CHECK_INTERVAL: Final = 24 * 60 * 60
TIMEOUT: Final = 4

# What reaching GitHub can raise: OSError covers URLError and timeouts.
_NETWORK_ERRORS: Final = (OSError, ValueError, http.client.HTTPException)

_VERSION_LINE: Final = re.compile(r'^VERSION\s*=\s*"([^"]+)"', re.M)


def disabled() -> bool:
    """Say whether EXAMSHELP_NO_UPDATE_CHECK turns the check off."""
    return os.environ.get("EXAMSHELP_NO_UPDATE_CHECK", "") not in ("", "0")


def parse(version: str | None) -> tuple[int, ...]:
    """Turn "v0.6.0" into (0, 6, 0); anything unparseable sorts lowest."""
    numbers = re.findall(r"\d+", version or "")
    return tuple(int(n) for n in numbers[:3]) or (0,)


def is_newer(candidate: str, current: str = VERSION) -> bool:
    """Say whether `candidate` is a later version than `current`."""
    return parse(candidate) > parse(current)


def cache_path(state_file: str) -> str:
    """Return the update cache, which sits beside the state file."""
    return os.path.join(
        os.path.dirname(os.path.abspath(state_file)), ".examshelp_update.json"
    )


def _read_cache(state_file: str) -> tuple[str | None, float]:
    """Return (latest, checked_at) from the cache; (None, 0) if unusable."""
    try:
        with open(cache_path(state_file), encoding="utf-8") as f:
            record = json.load(f)
    except (OSError, ValueError):
        return None, 0.0
    if not isinstance(record, dict):
        return None, 0.0
    latest = record.get("latest")
    checked_at = record.get("checked_at")
    return (
        latest if isinstance(latest, str) else None,
        checked_at if isinstance(checked_at, (int, float)) else 0.0,
    )


def _write_cache(state_file: str, latest: str) -> None:
    """Record what we heard; a failure only means we ask again tomorrow."""
    record = {"latest": latest, "checked_at": time.time()}
    path = cache_path(state_file)
    temporary = f"{path}.tmp"
    try:
        with open(temporary, "w", encoding="utf-8") as f:
            json.dump(record, f)
        os.replace(temporary, path)
    except OSError:
        return


def fetch_latest(
    url: str | None = None, timeout: float = TIMEOUT
) -> str | None:
    """Return the published version string, or None if we cannot tell.

    The default is read here rather than bound at import, so a test can point
    SOURCE_URL somewhere it controls and have it actually take effect.
    """
    if disabled():
        return None
    try:
        with urllib.request.urlopen(
            url or SOURCE_URL, timeout=timeout
        ) as response:
            body = response.read(4096).decode("utf-8", "replace")
    except _NETWORK_ERRORS:
        return None
    found = _VERSION_LINE.search(body)
    return found.group(1) if found else None


def pending(state_file: str) -> str | None:
    """Return a newer version we already heard about, or None. No waiting."""
    latest, _ = _read_cache(state_file)
    return latest if latest and is_newer(latest) else None


def refresh_later(state_file: str) -> threading.Thread | None:
    """Start the daily check in the background; return the thread or None."""
    if disabled():
        return None
    _, checked_at = _read_cache(state_file)
    if time.time() - checked_at < CHECK_INTERVAL:
        return None

    def run() -> None:
        latest = fetch_latest()
        if latest:
            _write_cache(state_file, latest)

    thread = threading.Thread(target=run, daemon=True)
    thread.start()
    return thread


def check_now(state_file: str) -> str | None:
    """Check now, for `version`; return the published version or None."""
    latest = fetch_latest()
    if latest:
        _write_cache(state_file, latest)
    return latest
