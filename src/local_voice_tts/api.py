"""Local OpenAI-compatible speech API (``/v1/audio/speech``).

Lets other local tools and agents use LocalVoiceTTS without Muse or
any cloud account: point an OpenAI client at ``http://127.0.0.1:8766/v1``
with any dummy API key. The server is off until you run
``local-voice-tts api``, binds loopback only, refuses non-loopback
binds and foreign Host headers, and has no login because it never
leaves your machine. Voice-profile cloning through the API still
requires recorded owner consent, and every response carries the
AI-voice disclosure (file metadata where the format supports it, plus
an ``X-AI-Voice-Disclosure`` header).
"""

import json
import subprocess
import tempfile
import threading
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

from . import models as model_manager
from . import paths, profiles
from .disclosure import disclosure
from .normalize import chunk as split_chunks
from .voices import VOICES, resolve

_LOOPBACK = {"127.0.0.1", "localhost", "::1"}
_MAX_INPUT_CHARS = 100_000

# OpenAI voice names mapped to local preset genders (language comes
# from the "language"/"lang" extension field, default English).
_OPENAI_VOICES = {
    "alloy": "female", "ash": "male", "ballad": "male",
    "coral": "female", "echo": "male", "fable": "male",
    "nova": "female", "onyx": "male", "sage": "female",
    "shimmer": "female", "verse": "male",
}

_FORMATS = {
    # response_format: (content type, ffmpeg codec args)
    "mp3": ("audio/mpeg", ["-codec:a", "libmp3lame", "-b:a", "192k"]),
    "wav": ("audio/wav", ["-codec:a", "pcm_s16le"]),
    "opus": ("audio/opus", ["-codec:a", "libopus", "-b:a", "128k"]),
    "aac": ("audio/aac", ["-codec:a", "aac", "-b:a", "192k"]),
    "flac": ("audio/flac", ["-codec:a", "flac"]),
    "pcm": ("audio/pcm", ["-codec:a", "pcm_s16le", "-ar", "24000",
                          "-f", "s16le"]),
}


@dataclass
class SpeechRequest:
    text: str
    lang: str = "en"
    gender: str = "female"
    engine: str = "supertonic"
    speed: float = 1.0
    steps: int = 12
    profile_slug: str | None = None
    response_format: str = "mp3"
    model_id: str = "supertonic-3"


def parse_speech_request(data: dict) -> SpeechRequest:
    """Validate an OpenAI-style speech payload (plus local extensions)."""
    if not isinstance(data, dict):
        raise ValueError("request body must be a JSON object")
    text = str(data.get("input") or data.get("text") or "").strip()
    if not text:
        raise ValueError("input is required")
    if len(text) > _MAX_INPUT_CHARS:
        raise ValueError(f"input too long (max {_MAX_INPUT_CHARS} chars)")
    model = model_manager.resolve_model(data.get("model"))
    lang = str(data.get("language") or data.get("lang") or "en").lower()
    if lang not in ("id", "en"):
        raise ValueError("language must be 'id' or 'en'")
    gender = str(data.get("gender") or "female").lower()
    profile_slug = data.get("profile") or None
    voice = str(data.get("voice") or "").strip()
    if voice.startswith("profile:"):
        profile_slug = voice.split(":", 1)[1]
    elif voice in VOICES:
        lang, gender = VOICES[voice].lang, VOICES[voice].gender
    elif voice.lower() in _OPENAI_VOICES:
        gender = _OPENAI_VOICES[voice.lower()]
    elif voice.lower() in ("female", "male"):
        gender = voice.lower()
    elif voice:
        # A bare slug is treated as a voice profile name.
        profile_slug = voice
    if gender not in ("female", "male"):
        raise ValueError("gender must be 'female' or 'male'")
    response_format = str(data.get("response_format") or "mp3").lower()
    if response_format not in _FORMATS:
        raise ValueError(
            "response_format must be one of "
            + ", ".join(sorted(_FORMATS)))
    speed = float(data.get("speed", 1.0))
    if not 0.25 <= speed <= 4.0:
        raise ValueError("speed must be between 0.25 and 4.0")
    return SpeechRequest(
        text=text, lang=lang, gender=gender, engine=model.engine,
        speed=speed, steps=int(data.get("steps", 12)),
        profile_slug=profile_slug, response_format=response_format,
        model_id=model.id)


def _encode(parts: list[Path], out: Path, response_format: str,
            lang: str) -> Path:
    """Concatenate wav parts and encode with AI-disclosure metadata."""
    content_type, codec = _FORMATS[response_format]
    listing = out.with_suffix(".concat.txt")
    listing.write_text(
        "".join(f"file '{p.resolve()}'\n" for p in parts),
        encoding="utf-8")
    try:
        subprocess.run(
            ["ffmpeg", "-y", "-v", "error", "-f", "concat", "-safe", "0",
             "-i", str(listing), *codec,
             "-metadata", "title=LocalVoiceTTS (AI voice)",
             "-metadata", "artist=LocalVoiceTTS (AI voice)",
             "-metadata", f"comment={disclosure(lang)}",
             str(out)], check=True, capture_output=True, text=True)
    except FileNotFoundError:
        raise RuntimeError("ffmpeg is required for audio encoding") from None
    except subprocess.CalledProcessError as exc:
        raise RuntimeError(f"ffmpeg failed: {exc.stderr.strip()}") from None
    finally:
        listing.unlink(missing_ok=True)
    return out


def synthesize_speech(request: SpeechRequest, synth_fn=None) -> tuple[bytes, str, str]:
    """Synthesize one request; returns (audio, content_type, disclosure).

    Long input is chunked automatically. Profile cloning refuses
    profiles without recorded owner consent (PermissionError).
    """
    lang, gender, engine = request.lang, request.gender, request.engine
    speaker_wav = None
    if request.profile_slug:
        profile = profiles.get_profile(request.profile_slug)
        speaker_wav = str(profile.require_consent())
        lang, gender = profile.lang, profile.gender
        if engine not in ("pokka", "voxcpm"):
            engine = "voxcpm"  # cloning needs a cloning engine
    voice = resolve(lang, gender)
    if synth_fn is None:
        from .engines import synth

        def synth_fn(piece, v, out):
            return synth(piece, v, out, speed=request.speed,
                         speaker_wav=speaker_wav, engine=engine,
                         steps=request.steps)

    content_type = _FORMATS[request.response_format][0]
    with tempfile.TemporaryDirectory() as td:
        parts = []
        for index, piece in enumerate(split_chunks(request.text), start=1):
            part = Path(td) / f"part-{index:03d}.wav"
            synth_fn(piece, voice, part)
            parts.append(part)
        out = Path(td) / f"speech.{request.response_format}"
        _encode(parts, out, request.response_format, lang)
        return out.read_bytes(), content_type, disclosure(lang)


def _openai_error(message: str, status: int, code: str) -> tuple[int, dict]:
    return status, {"error": {
        "message": message,
        "type": "invalid_request_error" if status < 500 else "server_error",
        "param": None,
        "code": code,
    }}


class _Handler(BaseHTTPRequestHandler):
    server_version = "LocalVoiceTTSAPI/1"
    synth_fn = None  # injectable for tests

    def log_message(self, *args):
        pass

    def _host_ok(self) -> bool:
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        return host.strip("[]").lower() in _LOOPBACK

    def _send(self, code: int, body: bytes, content_type: str,
              extra: dict | None = None) -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        for key, value in (extra or {}).items():
            self.send_header(key, value)
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, payload) -> None:
        self._send(code, json.dumps(payload).encode("utf-8"),
                   "application/json")

    def do_GET(self):
        if not self._host_ok():
            return self._json(*_openai_error("localhost only", 403,
                                             "localhost_only"))
        path = urlparse(self.path).path.rstrip("/") or "/"
        try:
            if path in ("/", "/health"):
                return self._json(200, {
                    "status": "ok", "service": "local-voice-tts",
                    "disclosure": disclosure("en")})
            if path == "/v1/models":
                return self._json(200, {"object": "list", "data": [
                    {"id": m["id"], "object": "model",
                     "owned_by": "local-voice-tts",
                     "licence": m["licence"],
                     "commercial_use": m["commercial_use"],
                     "downloaded": m["downloaded"]}
                    for m in model_manager.list_models()]})
            if path.startswith("/v1/models/"):
                model = model_manager.resolve_model(
                    unquote(path[len("/v1/models/"):]))
                status = model_manager.model_status(model)
                return self._json(200, {
                    "id": status["id"], "object": "model",
                    "owned_by": "local-voice-tts", **status})
            if path == "/v1/audio/voices":
                return self._json(200, {
                    "presets": [
                        {"id": v.key, "lang": v.lang, "gender": v.gender}
                        for v in VOICES.values()],
                    "openai_voice_names": sorted(_OPENAI_VOICES),
                    "profiles": [
                        {"id": f"profile:{p.slug}", "name": p.name,
                         "lang": p.lang, "gender": p.gender,
                         "consent": p.consent}
                        for p in profiles.list_profiles()],
                    "disclosure": {"en": disclosure("en"),
                                   "id": disclosure("id")}})
            return self._json(*_openai_error("not found", 404, "not_found"))
        except ValueError as exc:
            return self._json(*_openai_error(str(exc), 404, "not_found"))
        except Exception as exc:
            return self._json(*_openai_error(str(exc), 500, "server_error"))

    def do_POST(self):
        if not self._host_ok():
            return self._json(*_openai_error("localhost only", 403,
                                             "localhost_only"))
        path = urlparse(self.path).path.rstrip("/") or "/"
        if path != "/v1/audio/speech":
            return self._json(*_openai_error("not found", 404, "not_found"))
        try:
            length = int(self.headers.get("Content-Length") or 0)
            if length > 4 * 1024 * 1024:
                raise ValueError("request too large")
            data = json.loads(self.rfile.read(length) or b"{}")
            request = parse_speech_request(data)
            audio, content_type, label = synthesize_speech(
                request, synth_fn=self.synth_fn)
            return self._send(200, audio, content_type, {
                "X-AI-Voice-Disclosure": label,
                "Content-Disposition":
                    f'attachment; filename="speech.{request.response_format}"',
            })
        except PermissionError as exc:
            return self._json(*_openai_error(str(exc), 403,
                                             "consent_required"))
        except (ValueError, FileNotFoundError) as exc:
            return self._json(*_openai_error(str(exc), 400,
                                             "invalid_request"))
        except Exception as exc:
            return self._json(*_openai_error(str(exc), 500, "server_error"))


def make_server(port: int = 8766, host: str = "127.0.0.1",
                synth_fn=None) -> ThreadingHTTPServer:
    if host not in _LOOPBACK:
        raise ValueError(
            "the API is localhost-only by design; "
            f"refusing to bind {host!r}")
    paths.ensure_dirs()
    handler = type("APIHandler", (_Handler,),
                   {"synth_fn": staticmethod(synth_fn) if synth_fn else None})
    return ThreadingHTTPServer((host, port), handler)


def serve(port: int = 8766) -> int:
    server = make_server(port=port)
    url = f"http://127.0.0.1:{server.server_address[1]}/v1"
    print(f"LocalVoiceTTS API: {url}  (localhost only, Ctrl+C to stop)")
    print("OpenAI-compatible: POST /v1/audio/speech, any dummy API key.")
    print(f"Data directory: {paths.data_dir()}")
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nAPI stopped")
    finally:
        server.server_close()
    return 0
