---
title: LocalVoiceTTS
emoji: 🎙️
colorFrom: purple
colorTo: blue
sdk: static
app_file: index.html
pinned: false
license: mit
short_description: Local Indonesian + English TTS, three engines
---

# LocalVoiceTTS

Local, offline text-to-speech for Indonesian + English with three engines:

- **Supertonic 3** (default) — F1 female / M1 male presets, official ID + EN, CPU ONNX
- **Pokka** — Rust runtime, Apache-2.0, 25 languages incl. Indonesian (one ID male preset)
- **VoxCPM2** — voice design and consent-gated cloning

Listen to the samples in this Space, then run it locally:

```bash
pip install git+https://github.com/Orlinkzz/local-voice-tts.git
local-voice-tts "Halo dunia" --lang id --gender female
```

Features: web studio, long-form/audiobook rendering with resume, voice
profiles with recorded consent, OpenAI-compatible local API, MCP server,
Indonesian terbilang normalization (Rp37.000, dates, times).

Honest note: close to, not equal to, ElevenLabs for expressive Indonesian.
For plain narration it is clean and natural.

Source: https://github.com/Orlinkzz/local-voice-tts

Bluesky: https://bsky.app/profile/orlinkzz.bsky.social
