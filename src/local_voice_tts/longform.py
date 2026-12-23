"""Long-form narration / audiobook rendering.

Splits a manuscript into chapters (Markdown ``#``/``##`` headings, or
``Chapter 1`` / ``Bab 1`` lines) and paragraphs, synthesizes chunk by
chunk, and merges each chapter into one MP3 with the AI-voice disclosure
in its ID3 comment. Progress is kept in ``job.json`` inside the output
directory: re-running the same command skips finished chunks, so an
interrupted render resumes instead of starting over.
"""

import hashlib
import json
import re
import subprocess
import wave
from dataclasses import dataclass, field
from pathlib import Path

from .disclosure import disclosure
from .normalize import chunk as split_chunks
from .profiles import slugify
from .voices import Voice, resolve

_HEADING = re.compile(r"^#{1,2}\s+(.*\S)\s*$")
_CHAPTER_LINE = re.compile(
    r"^(?:chapter|bab)\s+\d+\b.*$", re.IGNORECASE)


@dataclass
class Chapter:
    title: str
    paragraphs: list[str] = field(default_factory=list)

    def chunks(self, max_chars: int = 280) -> list[tuple[int, str]]:
        """(paragraph index, chunk text) pairs, in reading order."""
        out = []
        for index, paragraph in enumerate(self.paragraphs):
            for piece in split_chunks(paragraph, max_chars=max_chars):
                out.append((index, piece))
        return out


def parse_chapters(text: str, default_title: str = "Chapter 1") -> list[Chapter]:
    """Split manuscript text into chapters and paragraphs."""
    chapters: list[Chapter] = []
    current: Chapter | None = None
    paragraph: list[str] = []

    def flush_paragraph() -> None:
        nonlocal paragraph
        if current is not None and paragraph:
            joined = " ".join(line.strip() for line in paragraph).strip()
            if joined:
                current.paragraphs.append(joined)
        paragraph = []

    for raw in text.splitlines():
        line = raw.strip()
        heading = _HEADING.match(line)
        if heading or _CHAPTER_LINE.match(line):
            flush_paragraph()
            title = heading.group(1) if heading else line
            current = Chapter(title=title)
            chapters.append(current)
            # The heading itself is read aloud as the chapter opener.
            current.paragraphs.append(title if title.endswith((".", "!", "?"))
                                      else title + ".")
        elif not line:
            flush_paragraph()
        else:
            if current is None:
                current = Chapter(title=default_title)
                chapters.append(current)
            paragraph.append(line)
    flush_paragraph()
    return [c for c in chapters if c.paragraphs]


def _silence(path: Path, seconds: float = 0.45, sample_rate: int = 48000) -> Path:
    if not path.is_file():
        with wave.open(str(path), "wb") as w:
            w.setnchannels(1)
            w.setsampwidth(2)
            w.setframerate(sample_rate)
            w.writeframes(b"\x00\x00" * int(seconds * sample_rate))
    return path


def _merge_mp3(parts: list[Path], out: Path, title: str, lang: str) -> Path:
    """Concatenate wav parts into one tagged MP3 via ffmpeg."""
    listing = out.with_suffix(".concat.txt")
    listing.write_text(
        "".join(f"file '{p.resolve()}'\n" for p in parts), encoding="utf-8")
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
             "-i", str(listing), "-codec:a", "libmp3lame", "-b:a", "192k",
             "-metadata", f"title={title}",
             "-metadata", "artist=LocalVoiceTTS (AI voice)",
             "-metadata", f"comment={disclosure(lang)}",
             str(out)], check=True)
    finally:
        listing.unlink(missing_ok=True)
    return out


def _settings_fingerprint(settings: dict, text: str) -> str:
    payload = json.dumps(settings, sort_keys=True) + "\n" + text
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:16]


def render_book(text: str, out_dir: str | Path, lang: str = "en",
                gender: str = "female", engine: str = "supertonic",
                speed: float = 1.0, steps: int = 12,
                speaker_wav: str | None = None, title: str = "Audiobook",
                synth_fn=None, progress=None) -> dict:
    """Render a manuscript to per-chapter MP3s; resumable via job.json.

    ``synth_fn(text, voice, out_path)`` may be injected (tests); by
    default the real engines are used, cloning via ``speaker_wav``
    forces VoxCPM2. Returns a summary dict with chapter MP3 paths.
    """
    if synth_fn is None:
        from .engines import synth

        def synth_fn(piece: str, voice: Voice, out: Path) -> Path:
            return synth(piece, voice, out, speed=speed,
                         speaker_wav=speaker_wav, engine=engine, steps=steps)

    out_dir = Path(out_dir)
    parts_root = out_dir / "parts"
    parts_root.mkdir(parents=True, exist_ok=True)
    voice = resolve(lang, gender)
    chapters = parse_chapters(text, default_title=title)
    if not chapters:
        raise ValueError("no readable text in manuscript")

    settings = {"lang": lang, "gender": gender, "engine": engine,
                "speed": speed, "steps": steps,
                "speaker_wav": speaker_wav, "title": title}
    fingerprint = _settings_fingerprint(settings, text)
    job_path = out_dir / "job.json"
    job = {"fingerprint": fingerprint, "settings": settings,
           "chapters": []}
    if job_path.is_file():
        previous = json.loads(job_path.read_text(encoding="utf-8"))
        if previous.get("fingerprint") == fingerprint:
            job = previous  # resume: finished chunks are skipped below

    silence = _silence(parts_root / "silence.wav")
    rendered, synthesized, reused = [], 0, 0
    for number, chapter in enumerate(chapters, start=1):
        chapter_dir = parts_root / f"chapter-{number:02d}"
        chapter_dir.mkdir(parents=True, exist_ok=True)
        pieces = chapter.chunks()
        part_files: list[Path] = []
        last_paragraph = -1
        for index, (paragraph, piece) in enumerate(pieces, start=1):
            part = chapter_dir / f"chunk-{index:03d}.wav"
            if part.is_file() and part.stat().st_size > 0:
                reused += 1
            else:
                synth_fn(piece, voice, part)
                synthesized += 1
                if progress:
                    progress(number, len(chapters), index, len(pieces))
            if paragraph != last_paragraph and part_files:
                part_files.append(silence)  # pause between paragraphs
            part_files.append(part)
            last_paragraph = paragraph
        mp3 = out_dir / f"{number:02d}-{slugify(chapter.title)}.mp3"
        _merge_mp3(part_files, mp3, f"{title} — {chapter.title}", lang)
        rendered.append(str(mp3))
        job["chapters"] = [
            {"title": c.title, "mp3": Path(p).name}
            for c, p in zip(chapters[:number], rendered)]
        job_path.write_text(json.dumps(job, indent=2, ensure_ascii=False),
                            encoding="utf-8")

    (out_dir / "DISCLOSURE.txt").write_text(
        disclosure(lang) + "\n", encoding="utf-8")
    return {"title": title, "out_dir": str(out_dir), "chapters": rendered,
            "chunks_synthesized": synthesized, "chunks_reused": reused}


def render_batch(files: list[str | Path], out_root: str | Path,
                 **kwargs) -> list[dict]:
    """Render several manuscripts one after another (a simple queue).

    Each manuscript gets its own output directory and is resumable on
    its own; a failure in one does not stop the rest of the queue.
    """
    results = []
    for file in files:
        file = Path(file)
        out_dir = Path(out_root) / slugify(file.stem)
        try:
            summary = render_book(
                file.read_text(encoding="utf-8"), out_dir,
                title=kwargs.pop("title", None) or file.stem, **kwargs)
            summary["source"] = str(file)
            summary["ok"] = True
        except Exception as exc:  # keep the queue moving, report at end
            summary = {"source": str(file), "ok": False, "error": str(exc)}
        results.append(summary)
    return results
