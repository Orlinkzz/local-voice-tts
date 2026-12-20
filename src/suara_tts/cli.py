"""suara-tts CLI: local Indonesian + English TTS powered by VoxCPM2."""

import argparse
import sys

from .engines import synth
from .voices import VOICES, resolve


def main(argv=None) -> int:
    p = argparse.ArgumentParser(
        prog="suara-tts",
        description="Local Indonesian + English TTS powered by VoxCPM2 "
                    "(cleaned voice, Apache-2.0)")
    p.add_argument("text", nargs="?", help="text to speak (or - for stdin)")
    p.add_argument("-o", "--out", default="output.wav")
    p.add_argument("--lang", choices=["id", "en"], default="id")
    p.add_argument("--gender", choices=["female", "male"], default="female")
    p.add_argument("--no-clean", action="store_true",
                   help="skip denoise/EQ cleaning of the output voice")
    p.add_argument("--speed", type=float, default=1.0)
    p.add_argument("--speaker-wav",
                   help="voice cloning reference wav (VoxCPM2)")
    p.add_argument("--list-voices", action="store_true")
    a = p.parse_args(argv)
    if a.list_voices:
        for v in VOICES.values():
            print(f"{v.key:10s} lang={v.lang} gender={v.gender} "
                  f"engine=VoxCPM2 {v.description}")
        return 0
    text = sys.stdin.read() if a.text in (None, "-") else a.text
    if not text.strip():
        p.error("no text given")
    voice = resolve(a.lang, a.gender)
    out = synth(text, voice, a.out, speed=a.speed,
                speaker_wav=a.speaker_wav, clean=not a.no_clean)
    print(out)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
