"""How wide text is on a terminal.

Kept separate from engine.ui so that the exercise pack can align its subject
headers without depending on the rendering layer. `len()` is not the answer:
Thai vowel and tone marks are combining characters that occupy no cell, so a
Thai label padded by character count comes out visibly short.
"""

import re
import unicodedata
from typing import Final

_SGR: Final = re.compile(r"\x1b\[[0-9;]*m")
_ZERO_WIDTH: Final = ("​", "‌", "‍")


def strip_ansi(text: object) -> str:
    """Return the text without its colour escape sequences."""
    return _SGR.sub("", str(text))


def char_width(ch: str) -> int:
    """Return the cells one character occupies.

    0 for combining marks, 2 for wide characters, else 1.
    """
    if unicodedata.category(ch) in ("Mn", "Me", "Cf"):
        return 0
    if ch in _ZERO_WIDTH:
        return 0
    if unicodedata.east_asian_width(ch) in ("W", "F"):
        return 2
    return 1


def display_width(text: str) -> int:
    """Return the terminal cells `text` occupies, ignoring escapes."""
    return sum(char_width(ch) for ch in strip_ansi(text))


def pad(text: str, width: int) -> str:
    """Right-pad to `width` display cells. Never truncates."""
    return text + " " * max(0, width - display_width(text))
