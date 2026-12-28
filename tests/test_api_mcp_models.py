import io
import json
import shutil
import sys
import threading
import urllib.error
import urllib.request
import wave

import pytest

sys.path.insert(0, "src")
from local_voice_tts import models as model_manager
from local_voice_tts import profiles
from local_voice_tts.api import make_server as make_api_server
from local_voice_tts.api import parse_speech_request
from local_voice_tts.mcp import handle_message, serve as mcp_serve
from local_voice_tts.studio import make_server as make_studio_server

needs_ffmpeg = pytest.mark.skipif(
    shutil.which("ffmpeg") is None, reason="ffmpeg required")


@pytest.fixture(autouse=True)
def data_home(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCAL_VOICE_TTS_HOME", str(tmp_path / "data"))
    monkeypatch.setenv("LOCAL_VOICE_TTS_MODEL_DIR", str(tmp_path / "models"))
    return tmp_path


def write_wav(path, seconds=0.2, rate=48000):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x10\x00" * int(seconds * rate))
    return path


def fake_synth(text, voice, out):
    return write_wav(out)


def serve(server):
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    return f"http://127.0.0.1:{server.server_address[1]}"


def post_json(base, path, payload):
    request = urllib.request.Request(
        base + path, data=json.dumps(payload).encode(),
        headers={"Content-Type": "application/json",
                 "Authorization": "Bearer dummy-local-key"},
        method="POST")
    return urllib.request.urlopen(request)


# -- model manager ----------------------------------------------------

def test_models_catalogue_licences_and_commercial_flags():
    statuses = {m["id"]: m for m in model_manager.list_models()}
    assert statuses["supertonic-3"]["licence"] == "OpenRAIL-M"
    assert statuses["supertonic-3"]["commercial"] is True
    assert statuses["supertonic-3"]["commercial_use"] == \
        "allowed_with_restrictions"
    assert statuses["voxcpm2"]["licence"] == "Apache-2.0"
    assert statuses["voxcpm2"]["commercial_use"] == "allowed"
    # No non-commercial model is offered at all.
    assert all(m["commercial"] for m in statuses.values())
    assert model_manager.resolve_model("tts-1").id == "supertonic-3"
    assert model_manager.resolve_model("voxcpm").id == "voxcpm2"
    with pytest.raises(ValueError):
        model_manager.resolve_model("no-such-model")


def test_model_status_detects_downloaded_cache_and_size(tmp_path):
    cache = tmp_path / "models" / "supertonic-3"
    cache.mkdir(parents=True)
    (cache / "weights.onnx").write_bytes(b"x" * 2048)
    status = model_manager.model_status(
        model_manager.resolve_model("supertonic-3"))
    assert status["downloaded"] is True
    assert status["size_bytes"] == 2048
    other = model_manager.model_status(
        model_manager.resolve_model("voxcpm2"))
    assert other["downloaded"] is False
    assert other["size_bytes"] is None


def test_download_only_on_explicit_command(tmp_path, capsys):
    calls = []

    def downloader(model):
        calls.append(model.id)
        cache = tmp_path / "models" / model.id
        cache.mkdir(parents=True, exist_ok=True)
        (cache / "weights.bin").write_bytes(b"y" * 10)

    # Listing never downloads.
    model_manager.list_models()
    assert calls == []
    status = model_manager.download_model("supertonic-3",
                                          downloader=downloader)
    assert calls == ["supertonic-3"]
    assert status["downloaded"] is True

    from local_voice_tts.cli import main
    assert main(["models", "list"]) == 0
    out = capsys.readouterr().out
    assert "OpenRAIL-M" in out and "Apache-2.0" in out
    assert "commercial" in out
    assert main(["models", "list", "--json"]) == 0
    assert json.loads(capsys.readouterr().out)[0]["id"] == "supertonic-3"
    assert main(["models", "download", "bogus"]) == 1


# -- OpenAI-compatible API ---------------------------------------------

def test_parse_speech_request_voice_and_model_mapping():
    req = parse_speech_request(
        {"model": "tts-1", "input": "Halo.", "voice": "nova",
         "language": "id", "response_format": "wav"})
    assert (req.engine, req.lang, req.gender) == \
        ("supertonic", "id", "female")
    req = parse_speech_request(
        {"model": "voxcpm2", "input": "Halo.", "voice": "id-male"})
    assert (req.engine, req.lang, req.gender) == ("voxcpm", "id", "male")
    req = parse_speech_request({"input": "Halo.", "voice": "profile:mine"})
    assert req.profile_slug == "mine"
    with pytest.raises(ValueError):
        parse_speech_request({"input": ""})
    with pytest.raises(ValueError):
        parse_speech_request({"input": "x", "response_format": "ogg"})
    with pytest.raises(ValueError):
        parse_speech_request({"input": "x", "speed": 9})


def test_api_refuses_non_loopback():
    with pytest.raises(ValueError):
        make_api_server(port=0, host="0.0.0.0")


@needs_ffmpeg
def test_api_speech_models_and_consent_gate(tmp_path):
    ref = write_wav(tmp_path / "ref.wav")
    profiles.create_profile("mine", ref, consent=False, lang="id")
    server = make_api_server(port=0, synth_fn=fake_synth)
    base = serve(server)
    try:
        health = json.loads(urllib.request.urlopen(base + "/health").read())
        assert health["status"] == "ok"

        listed = json.loads(
            urllib.request.urlopen(base + "/v1/models").read())
        assert {m["id"] for m in listed["data"]} == \
            {"supertonic-3", "voxcpm2", "pokka"}

        response = post_json(base, "/v1/audio/speech", {
            "model": "tts-1", "input": "Halo dunia.", "voice": "nova",
            "language": "id", "response_format": "mp3"})
        audio = response.read()
        assert response.headers["Content-Type"] == "audio/mpeg"
        assert "AI" in response.headers["X-AI-Voice-Disclosure"]
        assert len(audio) > 0
        mp3 = tmp_path / "speech.mp3"
        mp3.write_bytes(audio)
        import subprocess
        probe = subprocess.run(
            ["ffprobe", "-v", "error", "-show_entries", "format_tags",
             "-of", "json", str(mp3)], capture_output=True, text=True)
        tags = json.loads(probe.stdout)["format"]["tags"]
        assert "AI" in tags.get("comment", "")

        # Profile cloning without recorded consent is refused (403).
        with pytest.raises(urllib.error.HTTPError) as excinfo:
            post_json(base, "/v1/audio/speech", {
                "input": "clone me", "voice": "profile:mine"})
        assert excinfo.value.code == 403
        error = json.loads(excinfo.value.read())["error"]
        assert error["code"] == "consent_required"

        # With consent the same call succeeds.
        profiles.create_profile("mine", ref, consent=True, lang="id",
                                overwrite=True)
        ok = post_json(base, "/v1/audio/speech", {
            "input": "Halo, ini suara saya.", "voice": "profile:mine",
            "response_format": "wav"})
        assert ok.headers["Content-Type"] == "audio/wav"
        assert len(ok.read()) > 0

        with pytest.raises(urllib.error.HTTPError) as excinfo:
            post_json(base, "/v1/audio/speech", {"input": ""})
        assert excinfo.value.code == 400
    finally:
        server.shutdown()
        server.server_close()


# -- MCP ----------------------------------------------------------------

@needs_ffmpeg
def test_mcp_protocol_tools_and_consent_gate(tmp_path):
    ref = write_wav(tmp_path / "ref.wav")
    profiles.create_profile("mine", ref, consent=False, lang="id")

    init = handle_message(
        {"jsonrpc": "2.0", "id": 1, "method": "initialize",
         "params": {"protocolVersion": "2024-11-05"}},
        synth_fn=fake_synth)
    assert init["result"]["serverInfo"]["name"] == "local-voice-tts"
    assert handle_message(
        {"jsonrpc": "2.0", "method": "notifications/initialized"}) is None

    tools = handle_message(
        {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
        synth_fn=fake_synth)
    names = {t["name"] for t in tools["result"]["tools"]}
    assert names == {"synthesize_speech", "list_voices", "list_models"}

    models = handle_message(
        {"jsonrpc": "2.0", "id": 3, "method": "tools/call",
         "params": {"name": "list_models", "arguments": {}}},
        synth_fn=fake_synth)
    listed = models["result"]["structuredContent"]["models"]
    assert {m["id"] for m in listed} == {"supertonic-3", "voxcpm2", "pokka"}

    refused = handle_message(
        {"jsonrpc": "2.0", "id": 4, "method": "tools/call",
         "params": {"name": "synthesize_speech",
                    "arguments": {"text": "clone me",
                                  "profile": "mine"}}},
        synth_fn=fake_synth)
    assert refused["result"]["isError"] is True
    assert "consent" in refused["result"]["content"][0]["text"]

    out = tmp_path / "mcp-out.mp3"
    done = handle_message(
        {"jsonrpc": "2.0", "id": 5, "method": "tools/call",
         "params": {"name": "synthesize_speech",
                    "arguments": {"text": "Halo dari MCP.",
                                  "language": "id",
                                  "output_path": str(out)}}},
        synth_fn=fake_synth)
    payload = done["result"]["structuredContent"]
    assert out.is_file() and payload["bytes"] > 0
    assert "AI" in payload["disclosure"]


@needs_ffmpeg
def test_mcp_stdio_loop(tmp_path):
    out = tmp_path / "stdio.wav"
    requests = "\n".join(json.dumps(m) for m in [
        {"jsonrpc": "2.0", "id": 1, "method": "initialize", "params": {}},
        {"jsonrpc": "2.0", "method": "notifications/initialized"},
        {"jsonrpc": "2.0", "id": 2, "method": "tools/call",
         "params": {"name": "synthesize_speech",
                    "arguments": {"text": "Hello MCP.",
                                  "response_format": "wav",
                                  "output_path": str(out)}}},
    ]) + "\n"
    stdout = io.StringIO()
    assert mcp_serve(stdin=io.StringIO(requests), stdout=stdout,
                     synth_fn=fake_synth) == 0
    replies = [json.loads(line) for line in stdout.getvalue().splitlines()]
    assert [r["id"] for r in replies] == [1, 2]
    assert out.is_file()


# -- studio model manager ----------------------------------------------

def test_studio_models_endpoint_and_download_button(tmp_path):
    calls = []

    def downloader(model):
        calls.append(model.id)
        cache = tmp_path / "models" / model.id
        cache.mkdir(parents=True, exist_ok=True)
        (cache / "weights.bin").write_bytes(b"z" * 5)

    server = make_studio_server(port=0, synth_fn=fake_synth,
                                model_downloader=downloader)
    base = serve(server)
    try:
        page = urllib.request.urlopen(base + "/").read().decode()
        assert "Models" in page and "Download weights" in page
        listed = json.loads(
            urllib.request.urlopen(base + "/api/models").read())
        assert {m["id"] for m in listed} == {"supertonic-3", "voxcpm2", "pokka"}
        assert calls == []  # listing never downloads
        status = json.loads(post_json(
            base, "/api/models/voxcpm2/download", {}).read())
        assert calls == ["voxcpm2"]
        assert status["downloaded"] is True
        assert status["licence"] == "Apache-2.0"
    finally:
        server.shutdown()
        server.server_close()
