"""Engines: Supertonic 3 (clean preset ID/EN, default), VoxCPM2
(voice design / cloning) and Pokka (fast Rust runtime, preset +
cloning). All local, Indonesian + English."""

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


SUPERTONIC_VOICES = {"female": "F1", "male": "M1"}


def synth_supertonic(text: str, voice: Voice, out: str | Path,
                     speed: float = 1.0, steps: int = 12) -> Path:
    """Synthesize with Supertonic 3 (Supertone, 99M ONNX, OpenRAIL-M).

    Default engine since the 2026-12-20 ID/EN benchmark: preset voices
    (F1 female / M1 male) are cleaner than VoxCPM2 voice-design output —
    no hiss, no robotic artefact — in both Indonesian and English.
    Raw output is quiet (~-25 LUFS), so it is loudness-normalized to
    -16 LUFS; no denoise/EQ is applied, the preset voice needs none.
    ``steps`` is the quality knob (5 low .. 12 high).
    """
    try:
        from supertonic import TTS
    except ImportError:
        raise RuntimeError("pip install local-voice-tts") from None
    tts = TTS(auto_download=True)
    style = tts.get_voice_style(voice_name=SUPERTONIC_VOICES[voice.gender])
    wav, _duration = tts.synthesize(
        text=normalize(text, voice.lang), voice_style=style,
        total_steps=steps, speed=speed, lang=voice.lang)
    out = Path(out)
    with tempfile.TemporaryDirectory() as td:
        raw = Path(td) / "raw.wav"
        tts.save_audio(wav, str(raw))
        _postprocess(raw, out, 1.0, clean=False, sample_rate=48000)
    return out


# Pokka built-in voices: Indonesian ships one preset ("id", male,
# FLEURS-R, CC-BY-4.0); English presets cover both genders. A female
# Indonesian request therefore uses the Indonesian preset too --
# language correctness beats gender for narration -- unless cloning.
POKKA_VOICES = {
    ("id", "female"): "id",
    ("id", "male"): "id",
    ("en", "female"): "en-gb-f",
    ("en", "male"): "en-gb-m",
}


def synth_pokka(text: str, voice: Voice, out: str | Path,
                speed: float = 1.0,
                speaker_wav: str | None = None) -> Path:
    """Synthesize with Pokka (bgub/pokka, 421M Q8, Apache-2.0).

    Optional third engine: Rust runtime, no PyTorch, Indonesian only
    in the full variant (Pokka Mini has no Indonesian). Weights
    (~497 MB) download on first use, or ahead of time with
    ``local-voice-tts models download pokka``. Cloning uses
    ``speaker_wav`` -- callers must already have recorded owner
    consent (voice profiles enforce this); Pokka itself has no
    consent gate, so never pass a reference recording directly
    without that check. Output is loudness-normalized to -16 LUFS.
    Requires Python 3.12+ (prebuilt pokka-tts wheels).
    """
    try:
        from pokka import PokkaTTS
    except ImportError:
        raise RuntimeError(
            "pip install 'local-voice-tts[pokka]' (Python 3.12+)") from None
    tts = PokkaTTS.from_pretrained("bgub/pokka", variant="pokka")
    if speaker_wav:
        preset = tts.encode_voice(speaker_wav, max_seconds=5.0)
    else:
        preset = POKKA_VOICES[(voice.lang, voice.gender)]
    wav, _info = tts.generate(normalize(text, voice.lang),
                              lang=voice.lang, voice=preset)
    out = Path(out)
    with tempfile.TemporaryDirectory() as td:
        raw = Path(td) / "raw.wav"
        _write_wav(raw, wav, tts.SAMPLE_RATE)
        _postprocess(raw, out, speed, clean=False, sample_rate=48000)
    return out


def synth(text: str, voice: Voice, out: str | Path, speed: float = 1.0,
          speaker_wav: str | None = None, clean: bool = True,
          engine: str = "supertonic", steps: int = 12) -> Path:
    """Synthesize Indonesian/English speech locally.

    ``engine="supertonic"`` (default): clean preset voice, best for
    narration. ``engine="pokka"``: fast Rust engine, preset voice or
    cloning from ``speaker_wav``. ``engine="voxcpm"``: VoxCPM2 voice
    design, or cloning from ``speaker_wav``. A bare ``speaker_wav``
    with the default engine still clones via VoxCPM2 (back-compat).
    VoxCPM2 output is cleaned unless ``clean=False``.
    """
    if engine == "pokka":
        return synth_pokka(text, voice, out, speed=speed,
                           speaker_wav=speaker_wav)
    if engine == "supertonic" and not speaker_wav:
        return synth_supertonic(text, voice, out, speed=speed, steps=steps)
    try:
        from voxcpm import VoxCPM
    except ImportError:
        raise RuntimeError("pip install 'local-voice-tts[voxcpm]'") from None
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
