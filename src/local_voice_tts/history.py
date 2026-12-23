"""Studio generation history: audio files + a JSONL index.

Each synthesis from the local studio is saved under the data directory's
``outputs/`` folder and indexed in ``history.jsonl`` so the studio can
list, replay and re-download past generations.
"""

import json
import secrets
from datetime import datetime, timezone
from pathlib import Path

from . import paths


def _index() -> Path:
    return paths.data_dir() / "history.jsonl"


def new_output_path(extension: str = ".wav") -> tuple[str, Path]:
    """Reserve a fresh output file name; returns (entry id, path)."""
    paths.outputs_dir().mkdir(parents=True, exist_ok=True)
    entry_id = (datetime.now(timezone.utc).strftime("%Y%m%d-%H%M%S")
                + "-" + secrets.token_hex(3))
    return entry_id, paths.outputs_dir() / f"{entry_id}{extension}"


def record(entry_id: str, file_name: str, text: str, lang: str,
           gender: str, engine: str, voice: str) -> dict:
    entry = {
        "id": entry_id,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "file": file_name,
        "text": text.strip()[:500],
        "lang": lang,
        "gender": gender,
        "engine": engine,
        "voice": voice,
    }
    paths.data_dir().mkdir(parents=True, exist_ok=True)
    with _index().open("a", encoding="utf-8") as fh:
        fh.write(json.dumps(entry, ensure_ascii=False) + "\n")
    return entry


def list_history(limit: int = 50) -> list[dict]:
    """Newest first; entries whose audio file vanished are skipped."""
    index = _index()
    if not index.is_file():
        return []
    entries = []
    for line in index.read_text(encoding="utf-8").splitlines():
        try:
            entry = json.loads(line)
        except ValueError:
            continue
        if (paths.outputs_dir() / entry.get("file", "")).is_file():
            entries.append(entry)
    return list(reversed(entries))[:limit]


def audio_path(entry_id: str) -> Path:
    """Resolve a history entry id to its audio file (no path escapes)."""
    for entry in list_history(limit=10000):
        if entry["id"] == entry_id:
            path = (paths.outputs_dir() / entry["file"]).resolve()
            if paths.outputs_dir().resolve() in path.parents \
                    and path.is_file():
                return path
    raise FileNotFoundError(f"history entry not found: {entry_id}")
