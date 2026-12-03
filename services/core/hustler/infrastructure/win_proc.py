from __future__ import annotations

import subprocess
import sys
from typing import TypedDict

WIN_NO_WINDOW: int = subprocess.CREATE_NO_WINDOW if sys.platform == "win32" else 0


class WinPopenKwargs(TypedDict, total=False):
    creationflags: int


def win_popen_kwargs() -> WinPopenKwargs:
    """Windows'ta konsolsuz alt süreçler için CREATE_NO_WINDOW sözlüğü döndürür."""
    return {"creationflags": WIN_NO_WINDOW} if WIN_NO_WINDOW else {}
