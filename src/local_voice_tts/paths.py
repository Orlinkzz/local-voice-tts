"""Local data directory: voice profiles, studio history and outputs.

Everything the studio / profile / long-form features store lives under one
per-user directory, never inside the repo:

- ``$LOCAL_VOICE_TTS_HOME`` when set (tests and power users),
- else ``$XDG_DATA_HOME/local-voice-tts`` / ``~/.local/share/local-voice-tts``
  on POSIX, ``%APPDATA%/local-voice-tts`` on Windows.
"""

import os
import sys
from pathlib import Path


def data_dir() -> Path:
    override = os.environ.get("LOCAL_VOICE_TTS_HOME")
    if override:
        return Path(override).expanduser()
    if sys.platform.startswith("win"):
        base = os.environ.get("APPDATA") or str(Path.home())
        return Path(base) / "local-voice-tts"
    xdg = os.environ.get("XDG_DATA_HOME")
    base = Path(xdg).expanduser() if xdg else Path.home() / ".local" / "share"
    return base / "local-voice-tts"


def profiles_dir() -> Path:
    return data_dir() / "profiles"


def outputs_dir() -> Path:
    return data_dir() / "outputs"


def ensure_dirs() -> Path:
    root = data_dir()
    profiles_dir().mkdir(parents=True, exist_ok=True)
    outputs_dir().mkdir(parents=True, exist_ok=True)
    return root
