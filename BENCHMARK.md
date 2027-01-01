# Benchmark ID/EN vs ElevenLabs — 2026-12-20

Goal: get as close to ElevenLabs quality as possible, locally, for
**Indonesian and English only**. Same script in both languages, female
voice, loudness-normalized to -16 LUFS for fair listening.

> ID: "Server kencang tidak menolong kalau query-nya boros. Satu halaman
> bisa memanggil database ratusan kali, dan pengguna yang merasakan
> lambatnya. Perbaiki cara aplikasi mengambil data, baru bicara soal
> upgrade server."
>
> EN: "A fast server cannot save a wasteful query. One page can hit the
> database hundreds of times, and your users feel every delay. Fix how
> the app fetches data before you pay for a bigger server."

## Candidates (research first)

| Engine | ID | EN | Licence (weights) | Verdict |
|---|---|---|---|---|
| **Supertonic 3** (99M ONNX) | official | official | OpenRAIL-M, commercial with use restrictions | **New default** |
| VoxCPM2 (2B) | official | official | Apache-2.0 | Keep for design/cloning |
| Chatterbox Multilingual V3 (0.5B) | **no** (Malay only) | excellent, vendor claims preferred over ElevenLabs | MIT, watermarked | Rejected: no Indonesian; CPU generation ~1 speech-token/sec on a 4-core server, impractical without GPU |
| Qwen3-TTS (0.6B/1.7B) | **no** (10 languages, no ID) | excellent | Apache-2.0 | Rejected: no Indonesian |
| Kokoro-82M | **no** | excellent, fast | Apache-2.0 | EN-only reference |
| OmniVoice / Fish S2 / F5-TTS | yes | yes | **non-commercial weights** | Rejected: licence |

## Measured on this machine (4-core shared CPU, no GPU)

| Sample | Duration | Generation | ASR check (Whisper base) |
|---|---|---|---|
| Supertonic 3 F1, ID, steps 12 | 14.9 s | 84 s | WER 13.3% — errors are ASR-side ("kecang", "databas"); text fully intelligible |
| Supertonic 3 F1, EN, steps 12 | 12.9 s | 72 s | **WER 0.0%** |
| Supertonic 3 F1, ID narration 28 s, steps 8 | 28.0 s | 102 s | intelligible; "query log" heard as "query lock" |
| Kokoro af_heart, EN (reference) | 6.1 s | — | **WER 0.0%** |
| VoxCPM2 Q4 steps 25, ID | — | >4 min for one sample, aborted | impractical at high steps on CPU |

Published intelligibility (MiniMax multilingual test, Indonesian WER):
ElevenLabs 1.06, VoxCPM2 1.08 — intelligibility is already close; the
gap listeners hear is **voice naturalness/expression**, not accuracy.

## Honest conclusion

- **Not equal to ElevenLabs.** ElevenLabs (v3/v4, native Indonesian
  voices, audio tags for emotion) still leads on acting/expression,
  especially Indonesian. API price checked 2026-12: US$0.08 per 1,000
  characters for quality models (~Rp1.472/1k chars at Rp18.400/USD).
- **Closest local, commercial-safe, ID+EN:** Supertonic 3 preset voice.
  It fixes the two complaints about the old VoxCPM2 samples — background
  hiss and robotic Indonesian — because it is a fixed preset voice, not
  voice-design generation. Trade-off: less expressive, no cloning in
  the open weights, OpenRAIL-M use restrictions + attribution.
- VoxCPM2 stays for voice design/cloning (Apache-2.0, no restrictions),
  ideally on GPU or with a clean reference clip + transcript
  (ultimate cloning), not description-only generation.
- Practical recipe for video narration: Supertonic 3, steps 12 for
  final renders (8 for drafts), loudnorm -16 LUFS, generate 2 takes
  and pick the better one.

## Pokka addendum — 2026-12-28

Pokka (bgub/pokka, 421M Q8, Apache-2.0 + Mimi/preset CC-BY-4.0) was
added as an optional third engine after comparing with
luqni/akal-starter, whose TTS is Pokka plus an Indonesian normalizer.
Same Indonesian script, preset voice `id` (male, FLEURS-R), CPU
backend, measured on this shared-CPU machine (not the author's
M4 Pro, where 9.7x realtime CPU is claimed):

| Sample | Duration | Generation | Notes |
|---|---|---|---|
| Pokka `id`, ID | 15.3 s | 77 s | RTF ~5.0 here — comparable to Supertonic 3 (84 s / 14.9 s), not realtime on this box |
| Pokka `id`, ID, normalized price/date/time sentence | 10.4 s | ~49 s incl. model load | `Rp37.000`, `28/12/2026`, `08.30` spelled out by the new terbilang normalizer |

Sample: [`examples/pokka-id-male.mp3`](examples/pokka-id-male.mp3)
(-16 LUFS). Indonesian naturalness is the author's own caveat for
lower-resource languages; judge the sample against
`examples/id-female.mp3` (Supertonic F1). Supertonic stays default
until listening says otherwise. Pokka's wins are licence
(Apache-2.0 vs OpenRAIL-M), cloning in the same engine, and speed
on stronger hardware.

## VoiceStudio recheck — 2027-01-01

VoiceStudio (voicestudio.sh, debpalash/VoiceStudio) is still an
AGPL-3.0 application; no code was copied into this MIT project
(clean-room ideas only: a model catalogue with licence verdicts, and
AI labelling inside the audio file). Its default OmniVoice weights
remain CC-BY-NC (non-commercial), so they stay rejected for
monetised content. Newer commercial-safe engines in its catalogue
were checked for Indonesian:

| Engine | ID | Licence | Size | Verdict |
|---|---|---|---|---|
| dots.tts | yes, benchmarked | Apache-2.0 | 2B, GPU ~6 GB | Not added: published Indonesian WER 2.71-3.91% vs VoxCPM2 1.08%; no ID quality jump |
| Confucius4-TTS | yes, 14 languages | Apache-2.0 (+ MIT/Apache components) | ~5 GB, 22.05 kHz | Candidate for a GPU test; unproven here |
| MOSS-TTS-Nano | **no** (20 languages, no ID) | Apache-2.0 | 100M, CPU | Rejected: no Indonesian |
| MOSS-TTS v1.5 | **no** (Malay, no ID) | Apache-2.0 | 8B, 17 GB | Rejected: no Indonesian, huge |
| KittenTTS / Kokoro | **no** | Apache-2.0 | tiny ONNX | Rejected: no Indonesian |

The Hugging Face Space stays static (free account: static Spaces, or
Gradio only on ZeroGPU for accounts older than 30 days; CPU Gradio
needs PRO), so no live synthesis was added. What was added instead:
a licence-verdict section on the Space and AI-disclosure ID3
metadata embedded in all five Space samples.
