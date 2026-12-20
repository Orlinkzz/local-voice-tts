"""local-voice-tts CLI: local Indonesian + English TTS (Supertonic 3 + VoxCPM2)."""

import argparse
import sys

from .engines import synth
from .voices import VOICES, resolve


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        prog="local-voice-tts",
        description="Local Indonesian + English TTS: Supertonic 3 clean "
                    "preset voice (default) or VoxCPM2 design/cloning")
    p.add_argument("text", nargs="?", help="text to speak (or - for stdin)")
    p.add_argument("-o", "--out", default="output.wav")
    p.add_argument("--lang", choices=["id", "en"], default="en")
    p.add_argument("--gender", choices=["female", "male"], default="female")
    p.add_argument("--no-clean", action="store_true",
                   help="skip denoise/EQ cleaning of the output voice")
    p.add_argument("--speed", type=float, default=1.0)
    p.add_argument("--engine", choices=["supertonic", "voxcpm"],
                   default="supertonic",
                   help="supertonic: clean preset narration (default); "
                        "voxcpm: voice design / cloning")
    p.add_argument("--steps", type=int, default=12,
                   help="Supertonic quality steps, 5 (low) to 12 (high)")
    p.add_argument("--speaker-wav",
                   help="voice cloning reference wav (forces VoxCPM2)")
    p.add_argument("--list-voices", action="store_true")
    a = p.parse_args(argv)
    if a.list_voices:
        for v in VOICES.values():
            print(f"{v.key:10s} lang={v.lang} gender={v.gender} "
                  f"supertonic={'F1' if v.gender == 'female' else 'M1'} "
                  f"voxcpm={v.description}")
        return 0
    text = sys.stdin.read() if a.text in (None, "-") else a.text
    if not text.strip():
        p.error("no text given")
    voice = resolve(a.lang, a.gender)
    out = synth(text, voice, a.out, speed=a.speed,
                speaker_wav=a.speaker_wav, clean=not a.no_clean,
                engine=a.engine, steps=a.steps)
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
