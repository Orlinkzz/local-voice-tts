"""Voice profiles: a saved reference recording for VoxCPM2 cloning.

A profile stores the reference audio, its transcript, and an explicit
owner-consent flag. Cloning from a profile is refused unless consent was
recorded when the profile was created — only clone voices you own or
have permission to use. Profiles live in the local data directory
(see ``paths.py``), never in the repo.
"""

import json
import re
import shutil
from dataclasses import asdict, dataclass, field
from datetime import datetime, timezone
from pathlib import Path

from . import paths

AUDIO_EXTENSIONS = {".wav", ".mp3", ".flac", ".ogg", ".m4a"}


def slugify(name: str) -> str:
    slug = re.sub(r"[^a-z0-9]+", "-", name.strip().lower()).strip("-")
    if not slug:
        raise ValueError("profile name must contain letters or digits")
    return slug


@dataclass
class VoiceProfile:
    slug: str
    name: str
    reference: str          # file name inside the profile directory
    transcript: str = ""
    lang: str = "en"        # "id" | "en"
    gender: str = "female"  # "female" | "male"
    consent: bool = False   # owner permission recorded at creation time
    consent_note: str = ""
    created_at: str = field(
        default_factory=lambda: datetime.now(timezone.utc).isoformat())

    @property
    def directory(self) -> Path:
        return paths.profiles_dir() / self.slug

    @property
    def reference_path(self) -> Path:
        return self.directory / self.reference

    def require_consent(self) -> Path:
        """Return the reference audio path, or refuse to clone."""
        if not self.consent:
            raise PermissionError(
                f"voice profile '{self.slug}' has no recorded owner "
                "consent; cloning is refused. Re-create it with consent "
                "only if you own this voice or have permission to use it.")
        if not self.reference_path.is_file():
            raise FileNotFoundError(
                f"reference audio missing: {self.reference_path}")
        return self.reference_path

    def to_dict(self) -> dict:
        return asdict(self)


def create_profile(name: str, audio: str | Path, transcript: str = "",
                   consent: bool = False, consent_note: str = "",
                   lang: str = "en", gender: str = "female",
                   overwrite: bool = False) -> VoiceProfile:
    """Save a reference recording as a named voice profile."""
    audio = Path(audio)
    if not audio.is_file():
        raise FileNotFoundError(f"reference audio not found: {audio}")
    if audio.suffix.lower() not in AUDIO_EXTENSIONS:
        raise ValueError(
            f"unsupported reference audio {audio.suffix!r}; "
            f"use one of {sorted(AUDIO_EXTENSIONS)}")
    if lang not in ("id", "en") or gender not in ("female", "male"):
        raise ValueError(f"unsupported lang/gender: {lang}/{gender}")
    slug = slugify(name)
    directory = paths.profiles_dir() / slug
    if directory.exists() and not overwrite:
        raise FileExistsError(
            f"voice profile '{slug}' already exists "
            "(delete it first or pass overwrite=True)")
    directory.mkdir(parents=True, exist_ok=True)
    reference = f"reference{audio.suffix.lower()}"
    shutil.copyfile(audio, directory / reference)
    profile = VoiceProfile(
        slug=slug, name=name.strip(), reference=reference,
        transcript=transcript.strip(), lang=lang, gender=gender,
        consent=bool(consent), consent_note=consent_note.strip())
    (directory / "profile.json").write_text(
        json.dumps(profile.to_dict(), indent=2, ensure_ascii=False),
        encoding="utf-8")
    return profile


def get_profile(slug_or_name: str) -> VoiceProfile:
    slug = slugify(slug_or_name)
    meta = paths.profiles_dir() / slug / "profile.json"
    if not meta.is_file():
        raise FileNotFoundError(f"voice profile not found: {slug}")
    return VoiceProfile(**json.loads(meta.read_text(encoding="utf-8")))


def list_profiles() -> list[VoiceProfile]:
    root = paths.profiles_dir()
    if not root.is_dir():
        return []
    profiles = []
    for meta in sorted(root.glob("*/profile.json")):
        try:
            profiles.append(
                VoiceProfile(**json.loads(meta.read_text(encoding="utf-8"))))
        except (ValueError, TypeError):
            continue  # skip a corrupt profile instead of breaking the list
    return profiles


def delete_profile(slug_or_name: str) -> None:
    profile = get_profile(slug_or_name)
    shutil.rmtree(profile.directory)
