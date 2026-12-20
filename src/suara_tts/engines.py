"""VoxCPM2 engine: Indonesian + English, cleaned voice output."""

import subprocess
import tempfile
import wave
from pathlib import Path

from .normalize import normalize
from .voices import Voice


def clean_filters() -> list[str]:
    """Voice-cleaning chain applied by default to VoxCPM2 output.

    Gentle FFT denoise removes the background hiss/artefacts heard in raw
    VoxCPM2 samples, a high-pass cuts rumble, presence EQ (3.5 kHz) and a
    light air lift (8 kHz) make narration clearer, a de-esser tames harsh
    sibilance, and light compression evens levels before loudnorm.
    Kept deliberately gentle: aggressive denoise makes speech sound robotic.
    """
    return [
        "highpass=f=70",
        "afftdn=nr=10:nf=-30:tn=1",
        "equalizer=f=3500:width_type=o:width=1:g=2",
        "equalizer=f=8000:width_type=o:width=1:g=1.5",
        "deesser=i=0.4",
        "acompressor=threshold=-18dB:ratio=2:attack=5:release=120",
    ]


def _postprocess(src: Path, out: Path, speed: float,
                 clean: bool = True, sample_rate: int = 48000) -> None:
    """Clean (denoise/EQ) + speed + loudness normalize via ffmpeg."""
    filters = clean_filters() if clean else []
    if speed != 1.0:
        filters.append(f"atempo={speed}")
    filters.append("loudnorm=I=-16:TP=-1.5:LRA=11")
    subprocess.run(["ffmpeg", "-y", "-v", "error", "-i", str(src),
                    "-af", ",".join(filters), "-ar", str(sample_rate),
                    str(out)], check=True)


def _write_wav(path: Path, audio, sample_rate: int) -> None:
    """Write float audio (numpy/torch/list) as 16-bit PCM wav."""
    import struct
    try:
        import numpy as np
        arr = np.asarray(audio, dtype="float32").reshape(-1)
        arr = np.clip(arr, -1.0, 1.0)
        frames = (arr * 32767).astype("<i2").tobytes()
    except ImportError:
        frames = b"".join(
            struct.pack("<h", int(max(-1, min(1, float(x))) * 32767))
            for x in audio)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(sample_rate)
        w.writeframes(frames)


def synth(text: str, voice: Voice, out: str | Path, speed: float = 1.0,
          speaker_wav: str | None = None, clean: bool = True) -> Path:
    """Synthesize speech with VoxCPM2 (OpenBMB, 2B, Apache-2.0).

    Indonesian + English, voice design from the preset description or
    cloning from ``speaker_wav``. Output is cleaned (denoise/EQ/loudnorm)
    unless ``clean=False``. GPU recommended (~8 GB VRAM); CPU works but
    is slow.
    """
    try:
        from voxcpm import VoxCPM
    except ImportError:
        raise RuntimeError("pip install suara-tts") from None
    model = VoxCPM.from_pretrained("openbmb/VoxCPM2", load_denoiser=False)
    body = normalize(text, voice.lang)
    if speaker_wav:
        wav = model.generate(text=body, reference_wav_path=speaker_wav,
                             cfg_value=2.0, inference_timesteps=10)
    else:
        wav = model.generate(text=voice.description + body,
                             cfg_value=2.0, inference_timesteps=10)
    out = Path(out)
    with tempfile.TemporaryDirectory() as td:
        raw = Path(td) / "raw.wav"
        _write_wav(raw, wav, model.tts_model.sample_rate)
        _postprocess(raw, out, speed, clean=clean, sample_rate=48000)
    return out
