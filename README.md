# LocalVoiceTTS

Local, offline text-to-speech for **Indonesian + English** with three
engines, picked by head-to-head benchmarks against ElevenLabs quality
(see [`BENCHMARK.md`](BENCHMARK.md)):

- **Supertonic 3** (default) — clean preset voices (F1 female / M1 male),
  official Indonesian + English, 99M ONNX, runs on CPU. This fixed the
  hiss and robotic Indonesian heard in earlier VoxCPM2 samples.
- **Pokka** — fast Rust-runtime engine (421M Q8, Apache-2.0), 25
  languages including Indonesian (full variant only), 40 preset
  voices, cloning from ~5 s. Optional: Python 3.12+.
- **VoxCPM2** — voice design from a description and voice cloning from
  your own reference recording, Apache-2.0.

Honest note: this is **close to, not equal to, ElevenLabs** — especially
expressive/acted Indonesian. For plain narration it is clean and natural.

Listen to samples in the browser:
[Hugging Face Space](https://huggingface.co/spaces/SenimanKode/local-voice-tts)
· [tts.aka.ai.id](https://tts.aka.ai.id/)

Samples (same script ID/EN, loudness-normalized -16 LUFS):

- Indonesian, female (Supertonic 3): [`examples/id-female.mp3`](examples/id-female.mp3)
- English, female (Supertonic 3): [`examples/en-female.mp3`](examples/en-female.mp3)
- Indonesian, male (Pokka preset `id`): [`examples/pokka-id-male.mp3`](examples/pokka-id-male.mp3)
- Indonesian, female (VoxCPM2, cleaned): [`examples/voxcpm2-id-female.mp3`](examples/voxcpm2-id-female.mp3)
- English, female (VoxCPM2, cleaned): [`examples/voxcpm2-en-female.mp3`](examples/voxcpm2-en-female.mp3)
- Long-form chapter MP3 (Supertonic 3, AI disclosure in ID3 comment):
  [`examples/longform-id.mp3`](examples/longform-id.mp3) ·
  [`examples/longform-en.mp3`](examples/longform-en.mp3)

## Features

- Indonesian and English narration, fully local/offline.
- `--engine supertonic` (default): preset F1/M1 voice, `--steps 5..12`
  quality knob, loudness-normalized to -16 LUFS, 48 kHz output.
- `--engine pokka`: Rust-runtime engine, preset voice (`id` male for
  Indonesian — Pokka ships one Indonesian preset — `en-gb-f`/`en-gb-m`
  for English) or cloning from a consent voice profile.
- `--engine voxcpm`: voice design by description, or cloning from your
  own reference recording with `--speaker-wav`.
- Pick `--lang id|en` and `--gender female|male`.
- Text normalization for Indonesian/English symbols and abbreviations
  (`N+1` → "en plus satu", `%` → "persen", `API` → "a pe i", …), plus
  Indonesian terbilang: `Rp37.000` → "tiga puluh tujuh ribu rupiah",
  `28/12/2026` → "dua puluh delapan Desember dua ribu dua puluh
  enam", `08.30` → "pukul delapan lewat tiga puluh menit".
- **Local web studio** (`local-voice-tts studio`): long text, engine and
  voice/profile picker, listen, history, download. Localhost only, no
  account, nothing exposed to your network, stops with Ctrl+C.
- **Long-form / audiobook** (`book` / `batch`): chapters split on `#`
  headings or `Chapter 1` / `Bab 1` lines, paragraphs chunked and queued,
  one tagged MP3 per chapter, interrupted renders resume from `job.json`
  instead of starting over.
- **Voice profiles** (`profile add/list/show/delete`, `--profile`):
  saved reference recording + transcript + recorded owner consent.
  Cloning from a profile without recorded consent is refused.
- **OpenAI-compatible local API** (`local-voice-tts api`):
  `POST /v1/audio/speech` on localhost, so other local tools/agents
  can synthesize without any cloud account.
- **MCP server** (`local-voice-tts mcp`): stdio tools
  `synthesize_speech`, `list_voices`, `list_models` for MCP clients.
- **Model manager** (`local-voice-tts models list`, studio Models
  section): licence, commercial-use status, download status and size
  per model. Weights download only on your explicit command.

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
.venv/bin/pip install -e '.[pokka]'   # + Pokka (Python 3.12+)
```

Model weights download on first synthesis, or explicitly ahead of
time with `local-voice-tts models download supertonic-3`
(Supertonic 3 ~400 MB, Pokka ~497 MB). `local-voice-tts models list`
shows what is already downloaded, how large it is, and each model's
licence.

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

# Indonesian with Pokka (fast Rust engine, male preset)
local-voice-tts "Harga Rp37.000 per bulan." --lang id --gender male \
  --engine pokka -o pokka-id.wav

# Clone a consent profile with Pokka instead of VoxCPM2
local-voice-tts "Halo, ini suara saya sendiri." --lang id \
  --engine pokka --profile my-voice -o clone-pokka.wav

# Voice design with VoxCPM2
local-voice-tts "Halo dunia." --lang id --engine voxcpm -o design.wav

# Clone your own voice (VoxCPM2)
local-voice-tts "Halo, ini suara saya sendiri." --lang id \
  --speaker-wav my-voice.wav -o clone.wav

local-voice-tts --list-voices
echo "Teks dari stdin juga bisa." | local-voice-tts --lang id -o stdin.wav
```

### Local web studio

```bash
local-voice-tts studio            # http://127.0.0.1:8765/ (Ctrl+C stops)
local-voice-tts studio --port 9000 --no-open
```

Paste long text, pick language/voice/engine or a voice profile, generate,
listen in the page, download, and replay past generations from History.
The studio binds loopback only and refuses non-localhost hosts; it has no
login because it never leaves your machine. Generations, profiles and
history live in a per-user data directory
(`~/.local/share/local-voice-tts/`, override with
`LOCAL_VOICE_TTS_HOME`), never in this repo.

### Long-form narration / audiobook

```bash
# Chapters split on "# Heading" or "Chapter 1" / "Bab 1" lines;
# each chapter becomes one MP3, re-running resumes finished chunks.
local-voice-tts book novel.md -o audiobook-out --lang id --title "Novel Saya"

# Queue several manuscripts; one failure does not stop the rest.
local-voice-tts batch bab-01.md bab-02.md bab-03.md -o audiobook-out --lang id
```

Output per book: `01-<chapter>.mp3`, `02-…`, a `DISCLOSURE.txt`, the
resumable `job.json`, and `parts/` chunk wavs. Chapter MP3s carry the
AI-voice disclosure in their ID3 comment (see below).

### Voice profiles (cloning with consent)

```bash
# Save your own reference recording; --consent records your permission.
local-voice-tts profile add my-voice --audio my-voice.wav --lang id \
  --transcript "Halo, ini rekaman suara saya." --consent

local-voice-tts profile list
local-voice-tts "Halo, ini suara saya sendiri." --lang id \
  --profile my-voice -o clone.wav
```

Profiles can also be created and picked in the studio. A profile saved
without `--consent` (or without ticking the consent box in the studio)
**cannot be used for cloning** — the CLI and studio refuse it. Only clone
voices you own or have permission to use.

### OpenAI-compatible local API

```bash
local-voice-tts api               # http://127.0.0.1:8766/v1 (Ctrl+C stops)
local-voice-tts api --port 9000
```

Point any OpenAI client at it with a dummy API key — it binds
loopback only, refuses non-localhost hosts, and has no login because
it never leaves your machine. It is off until you run it.

```bash
curl http://127.0.0.1:8766/v1/audio/speech \
  -H 'Content-Type: application/json' \
  -d '{"model":"tts-1","input":"Halo dunia.","voice":"nova",
       "language":"id","response_format":"mp3"}' -o halo.mp3
```

- `model`: `tts-1` / `supertonic-3` (default), `pokka`, or `voxcpm2`.
  A voice profile with `model: pokka` clones via Pokka; otherwise
  profiles clone via VoxCPM2. Consent is required either way.
- `voice`: preset `id-female`, `id-male`, `en-female`, `en-male`;
  OpenAI names (`nova`, `onyx`, …) map to a preset gender; or
  `profile:<slug>` to clone a saved voice profile — refused without
  recorded owner consent.
- Extensions beyond OpenAI: `language` (`id`/`en`), `gender`,
  `profile`, `steps`. Long input is chunked automatically.
- `response_format`: `mp3` (default), `wav`, `opus`, `aac`, `flac`,
  `pcm`. Responses carry the AI-voice disclosure in file metadata
  (where the format supports it) and an `X-AI-Voice-Disclosure`
  header. `GET /v1/models` and `GET /v1/audio/voices` list models
  (with licence/commercial-use status) and voices.

### MCP server (local agents)

```bash
local-voice-tts mcp               # stdio; the MCP client starts/stops it
```

Example MCP client configuration:

```json
{"mcpServers": {"local-voice-tts": {
  "command": "local-voice-tts", "args": ["mcp"]}}}
```

Tools: `synthesize_speech` (text, language, gender, model, profile,
response_format, speed, output_path — returns the saved file path and
the AI-voice disclosure), `list_voices`, and `list_models` (licence,
commercial-use status, download status, size; listing never
downloads). Profile cloning through MCP requires recorded owner
consent, exactly like the CLI and studio.

### Model manager

```bash
local-voice-tts models list                 # licence + status + size
local-voice-tts models list --json
local-voice-tts models show voxcpm2
local-voice-tts models download supertonic-3  # explicit download
```

The studio has the same list under **Models**, with a Download
weights button per model. Every model shows its weights licence and
whether commercial use is allowed, so a non-commercial model can
never be picked for monetised work by accident — currently both
offered models allow commercial use (Supertonic 3 with OpenRAIL-M
restrictions, VoxCPM2 under Apache-2.0). Listing/status never
downloads anything.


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
