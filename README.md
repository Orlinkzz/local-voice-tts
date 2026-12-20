# LocalVoiceTTS

Local, offline text-to-speech for **Indonesian + English** with two
engines, picked by a head-to-head benchmark against ElevenLabs quality
(see [`BENCHMARK.md`](BENCHMARK.md)):

- **Supertonic 3** (default) — clean preset voices (F1 female / M1 male),
  official Indonesian + English, 99M ONNX, runs on CPU. This fixed the
  hiss and robotic Indonesian heard in earlier VoxCPM2 samples.
- **VoxCPM2** — voice design from a description and voice cloning from
  your own reference recording, Apache-2.0.

Honest note: this is **close to, not equal to, ElevenLabs** — especially
expressive/acted Indonesian. For plain narration it is clean and natural.

Samples (same script ID/EN, loudness-normalized -16 LUFS):

- Indonesian, female (Supertonic 3): [`examples/id-female.mp3`](examples/id-female.mp3)
- English, female (Supertonic 3): [`examples/en-female.mp3`](examples/en-female.mp3)
- Indonesian, female (VoxCPM2, cleaned): [`examples/voxcpm2-id-female.mp3`](examples/voxcpm2-id-female.mp3)
- English, female (VoxCPM2, cleaned): [`examples/voxcpm2-en-female.mp3`](examples/voxcpm2-en-female.mp3)

## Features

- Indonesian and English narration, fully local/offline.
- `--engine supertonic` (default): preset F1/M1 voice, `--steps 5..12`
  quality knob, loudness-normalized to -16 LUFS, 48 kHz output.
- `--engine voxcpm`: voice design by description, or cloning from your
  own reference recording with `--speaker-wav` (forces VoxCPM2).
- Pick `--lang id|en` and `--gender female|male`.
- Text normalization for Indonesian/English symbols and abbreviations
  (`N+1` → "en plus satu", `%` → "persen", `API` → "a pe i", …).

## Cleaned voice (VoxCPM2)

Supertonic preset output needs no cleaning, only loudness normalization.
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

Measured on a shared 4-core CPU server (2026-12-20 benchmark):
Supertonic 3 steps 12 took ~84 s for 15 s of Indonesian audio
(steps 8: ~102 s for 28 s narration) — fine for offline/batch
narration, not realtime. VoxCPM2 on CPU is far slower; GPU recommended.

## Install

```bash
git clone https://github.com/Orlinkzz/local-voice-tts
cd local-voice-tts
python3 -m venv .venv
.venv/bin/pip install -e .            # Supertonic 3 engine
.venv/bin/pip install -e '.[voxcpm]'  # + VoxCPM2 design/cloning
```

Model weights download automatically on first use
(Supertonic 3 ~400 MB).

## Usage

```bash
# Indonesian, female (Supertonic 3 preset, default engine)
local-voice-tts "Server kencang tidak menolong query yang boros." \
  --lang id --gender female -o hello-id.wav

# English, female
local-voice-tts "A fast server cannot save a wasteful query." \
  --lang en --gender female -o hello.wav

# Indonesian, male, draft quality (faster)
local-voice-tts "Halo, ini narasi bahasa Indonesia." \
  --lang id --gender male --steps 8 -o hello-male-id.wav

# Voice design with VoxCPM2
local-voice-tts "Halo dunia." --lang id --engine voxcpm -o design.wav

# Clone your own voice (VoxCPM2)
local-voice-tts "Halo, ini suara saya sendiri." --lang id \
  --speaker-wav my-voice.wav -o clone.wav

local-voice-tts --list-voices
echo "Teks dari stdin juga bisa." | local-voice-tts --lang id -o stdin.wav
```

Python API:

```python
from local_voice_tts.engines import synth
from local_voice_tts.voices import resolve

synth("Halo dunia.", resolve("id", "female"), "hello-id.wav")
```

## Licenses — commercial use

- This repo's code: MIT.
- **Supertonic 3 weights: OpenRAIL-M** — commercial use allowed within
  its use restrictions; keep the licence/attribution
  ("Supertonic 3 © 2026 Supertone Inc.") when redistributing.
- **VoxCPM2 weights: Apache-2.0 — commercial use allowed**, no use
  restrictions. Pick VoxCPM2 if OpenRAIL-M terms do not fit.

Cloning note: only clone voices you own or have permission to use.

## AI voice disclosure — required when publishing

Generated speech must be labelled as machine-generated wherever you
publish it. Under Supertonic 3's OpenRAIL-M licence, publishing
generated audio **without** disclosing that it is machine-generated is
a prohibited use; VoxCPM2's upstream terms likewise ask for clear AI
labelling. Commercial use (including monetised educational content on
your own account) is allowed within those terms — the label is the
condition.

In practice, for every published video/post:

- Add a caption line such as "Narasi suara dibuat dengan AI
  (text-to-speech)." / "Voice narration generated with AI
  (text-to-speech)."
- Turn on the platform's AI-generated content label where available
  (Instagram/TikTok/YouTube all offer one).
- Never use generated or cloned voices for impersonation, fraud, or
  disinformation, and never clone someone else's voice without their
  permission.
