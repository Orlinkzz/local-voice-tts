"""Model manager: engine/model catalogue, licence and download status.

Only models this project actually offers are listed, and every entry
states its weights licence and whether commercial use is allowed, so a
non-commercial model can never be picked for monetised work by
accident. Listing/status never downloads anything: weights are fetched
only when the user explicitly runs ``local-voice-tts models download``
(or clicks Download in the studio), or when they synthesize and the
engine's own first-use download kicks in.
"""

import importlib.util
import os
from dataclasses import dataclass
from pathlib import Path

from . import paths


@dataclass(frozen=True)
class ModelInfo:
    id: str                 # stable slug used by CLI / API / studio
    engine: str             # "supertonic" | "voxcpm" | "pokka"
    name: str
    description: str
    licence: str            # weights licence
    commercial_use: str     # "allowed" | "allowed_with_restrictions"
                            # | "not_allowed"
    licence_note: str
    package: str            # importable python package name
    install_hint: str
    approx_download_mb: int | None
    cache_globs: tuple[str, ...]  # relative to candidate cache roots
    aliases: tuple[str, ...] = ()

    @property
    def commercial(self) -> bool:
        return self.commercial_use != "not_allowed"


MODELS: dict[str, ModelInfo] = {
    "supertonic-3": ModelInfo(
        id="supertonic-3",
        engine="supertonic",
        name="Supertonic 3",
        description="Clean preset voices (F1 female / M1 male), "
                    "Indonesian + English, 99M ONNX, CPU-friendly. "
                    "Default engine.",
        licence="OpenRAIL-M",
        commercial_use="allowed_with_restrictions",
        licence_note="Commercial use allowed within the OpenRAIL-M use "
                     "restrictions; generated speech must be labelled "
                     "as AI-generated when published, and the licence/"
                     "attribution kept when redistributing.",
        package="supertonic",
        install_hint="pip install local-voice-tts",
        approx_download_mb=400,
        cache_globs=(
            "supertonic3",  # supertonic package cache dir for v3
            "supertonic",
            "huggingface/hub/models--Supertone--supertonic-3",
            "huggingface/hub/models--supertone--supertonic-3",
            "huggingface/hub/models--Supertonic--supertonic-3",
        ),
        aliases=("supertonic", "tts-1", "tts-1-hd", "local-voice-tts"),
    ),
    "voxcpm2": ModelInfo(
        id="voxcpm2",
        engine="voxcpm",
        name="VoxCPM2",
        description="Voice design from a description and voice cloning "
                    "from your own reference recording. GPU "
                    "recommended.",
        licence="Apache-2.0",
        commercial_use="allowed",
        licence_note="Commercial use allowed, no use restrictions. "
                     "Only clone voices you own or have permission "
                     "to use, and label generated speech as "
                     "AI-generated when publishing.",
        package="voxcpm",
        install_hint="pip install 'local-voice-tts[voxcpm]'",
        approx_download_mb=None,
        cache_globs=(
            "huggingface/hub/models--openbmb--VoxCPM2",
            "huggingface/hub/models--openbmb--voxcpm2",
        ),
        aliases=("voxcpm", "openbmb/VoxCPM2"),
    ),
    "pokka": ModelInfo(
        id="pokka",
        engine="pokka",
        name="Pokka",
        description="Fast Rust-runtime engine (421M Q8), 25 languages "
                    "including Indonesian (full variant only; Mini "
                    "has no Indonesian), 40 preset voices, cloning "
                    "from ~5 s. Python 3.12+.",
        licence="Apache-2.0",
        commercial_use="allowed",
        licence_note="Code and weights Apache-2.0; incorporates "
                     "Kyutai Mimi (CC-BY-4.0) and preset voices "
                     "under their own licences (Indonesian preset "
                     "CC-BY-4.0) -- keep attribution. Only clone "
                     "voices you own or have permission to use, "
                     "and label generated speech as AI-generated.",
        package="pokka",
        install_hint="pip install 'local-voice-tts[pokka]'",
        approx_download_mb=497,
        cache_globs=(
            "huggingface/hub/models--bgub--pokka",
        ),
        aliases=("pokka-tts", "bgub/pokka"),
    ),
}


def resolve_model(model_id: str | None) -> ModelInfo:
    """Resolve an id/alias/engine name to a catalogue entry."""
    if not model_id:
        return MODELS["supertonic-3"]
    key = str(model_id).strip()
    if key in MODELS:
        return MODELS[key]
    lowered = key.lower()
    for model in MODELS.values():
        if lowered == model.engine or lowered in (
                alias.lower() for alias in model.aliases):
            return model
    raise ValueError(
        f"unknown model {model_id!r}; available: "
        + ", ".join(sorted(MODELS)))


def _cache_roots() -> list[Path]:
    roots: list[Path] = []
    override = os.environ.get("LOCAL_VOICE_TTS_MODEL_DIR")
    if override:
        roots.append(Path(override).expanduser())
    roots.append(paths.data_dir() / "models")
    hf_home = os.environ.get("HF_HOME")
    if hf_home:
        roots.append(Path(hf_home).expanduser().parent)
        roots.append(Path(hf_home).expanduser())
    roots.append(Path.home() / ".cache")
    # De-duplicate, keep order.
    seen, unique = set(), []
    for root in roots:
        if str(root) not in seen:
            seen.add(str(root))
            unique.append(root)
    return unique


def _dir_size(path: Path) -> int:
    total = 0
    seen: set[tuple[int, int]] = set()
    for entry in path.rglob("*"):
        try:
            if entry.is_file():
                # HF caches store weights as symlinks into blobs/;
                # follow them so the reported size is real, and
                # de-duplicate by inode so a blob linked from both
                # the snapshot and refs counts once.
                stat = entry.stat()
                key = (stat.st_dev, stat.st_ino)
                if key in seen:
                    continue
                seen.add(key)
                total += stat.st_size
        except OSError:
            continue
    return total


def _find_cache(model: ModelInfo) -> Path | None:
    for root in _cache_roots():
        for pattern in model.cache_globs:
            for candidate in (root / pattern, root / model.id,
                              root / model.engine):
                if candidate.is_dir() and any(candidate.iterdir()):
                    return candidate
    return None


def model_status(model: ModelInfo) -> dict:
    """Status dict for one model. Read-only; never downloads."""
    cache = _find_cache(model)
    size = _dir_size(cache) if cache else None
    return {
        "id": model.id,
        "engine": model.engine,
        "name": model.name,
        "description": model.description,
        "licence": model.licence,
        "commercial_use": model.commercial_use,
        "commercial": model.commercial,
        "licence_note": model.licence_note,
        "package": model.package,
        "package_installed":
            importlib.util.find_spec(model.package) is not None,
        "install_hint": model.install_hint,
        "downloaded": cache is not None,
        "cache_path": str(cache) if cache else None,
        "size_bytes": size,
        "approx_download_mb": model.approx_download_mb,
        "aliases": list(model.aliases),
    }


def list_models() -> list[dict]:
    return [model_status(model) for model in MODELS.values()]


def _default_downloader(model: ModelInfo) -> None:
    """Trigger the engine's own weight download (explicit user action)."""
    if model.engine == "supertonic":
        try:
            from supertonic import TTS
        except ImportError:
            raise RuntimeError(model.install_hint) from None
        TTS(auto_download=True)
        return
    if model.engine == "pokka":
        try:
            from pokka import PokkaTTS
        except ImportError:
            raise RuntimeError(model.install_hint) from None
        PokkaTTS.from_pretrained("bgub/pokka", variant="pokka")
        return
    try:
        from voxcpm import VoxCPM
    except ImportError:
        raise RuntimeError(model.install_hint) from None
    VoxCPM.from_pretrained("openbmb/VoxCPM2", load_denoiser=False)


def download_model(model_id: str, downloader=None) -> dict:
    """Download one model's weights. Only ever called on user command."""
    model = resolve_model(model_id)
    if not model.commercial:
        raise PermissionError(
            f"{model.name} is licensed {model.licence} (non-commercial) "
            "and is not offered for commercial use")
    (downloader or _default_downloader)(model)
    return model_status(model)


def human_size(size_bytes: int | None) -> str:
    if size_bytes is None:
        return "—"
    size = float(size_bytes)
    for unit in ("B", "KB", "MB", "GB"):
        if size < 1024 or unit == "GB":
            return f"{size:.0f} {unit}" if unit == "B" else f"{size:.1f} {unit}"
        size /= 1024
    return f"{size:.1f} GB"
