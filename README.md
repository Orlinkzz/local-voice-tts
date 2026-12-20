# SuaraTTS

Local, offline text-to-speech for **Bahasa Indonesia + English**, powered by
**[VoxCPM2](https://github.com/OpenBMB/VoxCPM)** — Apache-2.0, so commercial
use is allowed. The output voice is **cleaned by default** (denoise + EQ +
loudness normalization).

Cleaned samples, generated locally with VoxCPM2:

- Indonesian, female: [`examples/id-female.mp3`](examples/id-female.mp3)
- English, female: [`examples/en-female.mp3`](examples/en-female.mp3)

Honest note from listening tests: Indonesian output can still carry a slight
robotic artefact from the model itself. The cleaning chain reduces hiss and
noise; it cannot remove artefacts baked into the generated voice.

## Features

- Indonesian and English narration in one local model (VoxCPM2 supports 30
  languages in total).
- Voice design by description: pick `--lang id|en` and
  `--gender female|male`.
- Voice cloning from your own reference recording with `--speaker-wav`.
- Cleaned voice by default (see below), 48 kHz output.
- Text normalization for Indonesian/English symbols and abbreviations
  (`N+1` → "en plus satu", `%` → "persen", `API` → "a pe i", …).

## Cleaned voice (default on)

VoxCPM2 output passes an ffmpeg cleaning chain before loudness normalization
(`--no-clean` to skip):

`highpass 70 Hz → afftdn denoise (gentle, nr=10) → presence EQ +2 dB @
3.5 kHz → air EQ +1.5 dB @ 8 kHz → de-esser → light compression →
loudnorm -16 LUFS`

## System requirements

| | Minimum (works, slow) | Recommended |
|---|---|---|
| CPU | Modern 4-core x86-64 / Apple Silicon | 8-core, or any NVIDIA GPU |
| GPU | — (CPU batch rendering) | NVIDIA GPU with **≥8 GB VRAM** |
| RAM | 8 GB | 16 GB |
| Disk | ~10 GB free (model + Python deps) | SSD, ~10 GB free |
| OS / Python | Linux, macOS, or Windows; Python 3.10+; `ffmpeg` on PATH | same |

Measured on a shared CPU server (GGUF Q4 build): ~97 s to synthesize one
short sentence, ~2.2 GB peak RAM — fine for offline/batch narration, not
realtime. A GPU is far faster.

## Install

```bash
git clone https://github.com/Orlinkzz/suara-tts
cd suara-tts
python3 -m venv .venv
.venv/bin/pip install -e .
```

The VoxCPM2 weights download automatically on first use.

## Usage

```bash
# Indonesian, female (cleaned voice)
suara-tts "Server kencang tidak menolong query yang boros." \
  --lang id --gender female -o halo.wav

# English, female
suara-tts "A fast server cannot save a wasteful query." \
  --lang en --gender female -o hello.wav

# Indonesian, male
suara-tts "Halo, ini narasi bahasa Indonesia." \
  --lang id --gender male -o halo-pria.wav

# Clone your own voice
suara-tts "Halo, ini suara saya sendiri." --lang id \
  --speaker-wav my-voice.wav -o clone.wav

# Raw VoxCPM2 output without the cleaning chain
suara-tts "Halo dunia." --lang id --no-clean -o raw.wav

suara-tts --list-voices
echo "Teks dari stdin juga bisa." | suara-tts --lang id -o stdin.wav
```

Python API:

```python
from suara_tts.engines import synth
from suara_tts.voices import resolve

synth("Halo dunia.", resolve("id", "female"), "halo.wav")
```

## Licenses — commercial use

- This repo's code: MIT.
- **VoxCPM2 weights: Apache-2.0 — commercial use allowed.** SuaraTTS is safe
  to use for commercial narration.

Cloning note: only clone voices you own or have permission to use.
