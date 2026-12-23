import base64
import json
import shutil
import sys
import threading
import urllib.error
import urllib.request
import wave

import pytest

sys.path.insert(0, "src")
from local_voice_tts import history, profiles
from local_voice_tts.longform import parse_chapters, render_batch, render_book
from local_voice_tts.studio import make_server, synthesize_text

needs_ffmpeg = pytest.mark.skipif(
    shutil.which("ffmpeg") is None, reason="ffmpeg required")


@pytest.fixture(autouse=True)
def data_home(tmp_path, monkeypatch):
    monkeypatch.setenv("LOCAL_VOICE_TTS_HOME", str(tmp_path / "data"))
    return tmp_path


def write_wav(path, seconds=0.2, rate=48000):
    with wave.open(str(path), "wb") as w:
        w.setnchannels(1)
        w.setsampwidth(2)
        w.setframerate(rate)
        w.writeframes(b"\x10\x00" * int(seconds * rate))
    return path


def fake_synth(calls=None):
    def synth_fn(text, voice, out):
        if calls is not None:
            calls.append(text)
        return write_wav(out)
    return synth_fn


# -- voice profiles ---------------------------------------------------

def test_profile_without_consent_cannot_clone(tmp_path):
    ref = write_wav(tmp_path / "ref.wav")
    profile = profiles.create_profile("My Voice", ref, transcript="halo")
    assert profile.slug == "my-voice"
    assert profile.consent is False
    with pytest.raises(PermissionError):
        profile.require_consent()


def test_profile_with_consent_clones_and_lists(tmp_path):
    ref = write_wav(tmp_path / "ref.wav")
    profile = profiles.create_profile(
        "Suara Saya", ref, transcript="halo dunia", consent=True,
        lang="id", gender="male")
    assert profile.require_consent().is_file()
    assert [p.slug for p in profiles.list_profiles()] == ["suara-saya"]
    assert profiles.get_profile("Suara Saya").transcript == "halo dunia"
    profiles.delete_profile("suara-saya")
    assert profiles.list_profiles() == []


def test_profile_rejects_bad_audio(tmp_path):
    bogus = tmp_path / "ref.txt"
    bogus.write_text("not audio")
    with pytest.raises(ValueError):
        profiles.create_profile("x", bogus, consent=True)
    with pytest.raises(FileNotFoundError):
        profiles.create_profile("x", tmp_path / "missing.wav", consent=True)


def test_cli_profile_add_list_and_clone_gate(tmp_path, capsys):
    from local_voice_tts.cli import main
    ref = write_wav(tmp_path / "ref.wav")
    assert main(["profile", "add", "mine", "--audio", str(ref),
                 "--lang", "id"]) == 0
    assert main(["profile", "list"]) == 0
    assert "consent=NO" in capsys.readouterr().out
    # Cloning without recorded consent is refused before any synthesis.
    assert main(["halo", "--lang", "id", "--profile", "mine"]) == 1
    assert "consent" in capsys.readouterr().err


# -- long-form --------------------------------------------------------

def test_parse_chapters_markdown_and_bab():
    text = ("Pembuka tanpa judul.\n\n# Bab Satu\nIsi pertama.\n\n"
            "Paragraf kedua.\n\nBab 2 Lanjutan\nIsi bab dua.\n")
    chapters = parse_chapters(text)
    assert [c.title for c in chapters] == [
        "Chapter 1", "Bab Satu", "Bab 2 Lanjutan"]
    assert chapters[1].paragraphs[0] == "Bab Satu."
    assert "Paragraf kedua." in chapters[1].paragraphs


@needs_ffmpeg
def test_render_book_mp3_disclosure_and_resume(tmp_path):
    calls = []
    text = "# Chapter One\nHello world. This is a test.\n\nSecond paragraph here.\n"
    out = tmp_path / "book"
    summary = render_book(text, out, title="Demo",
                          synth_fn=fake_synth(calls))
    assert len(summary["chapters"]) == 1
    mp3 = out / "01-chapter-one.mp3"
    assert mp3.is_file() and mp3.stat().st_size > 0
    assert "AI-generated voice" in (out / "DISCLOSURE.txt").read_text()
    assert (out / "job.json").is_file()
    first_calls = len(calls)
    assert first_calls == summary["chunks_synthesized"] > 0

    # Resume: nothing is synthesized again, chunks are reused.
    again = render_book(text, out, title="Demo", synth_fn=fake_synth(calls))
    assert len(calls) == first_calls
    assert again["chunks_synthesized"] == 0
    assert again["chunks_reused"] == first_calls

    # MP3 carries the disclosure in its metadata.
    import subprocess
    probe = subprocess.run(
        ["ffprobe", "-v", "error", "-show_entries", "format_tags",
         "-of", "json", str(mp3)], capture_output=True, text=True)
    tags = json.loads(probe.stdout)["format"]["tags"]
    assert "AI-generated" in tags.get("comment", "")
    assert "Demo" in tags.get("title", "")


@needs_ffmpeg
def test_render_batch_queue_continues_on_failure(tmp_path):
    good = tmp_path / "good.txt"
    good.write_text("# Start\nHello there.\n")
    missing = tmp_path / "missing.txt"
    results = render_batch([missing, good], tmp_path / "out",
                           synth_fn=fake_synth())
    assert [r["ok"] for r in results] == [False, True]
    assert results[1]["chapters"]


# -- studio -----------------------------------------------------------

def test_studio_refuses_non_loopback():
    with pytest.raises(ValueError):
        make_server(port=0, host="0.0.0.0")


@needs_ffmpeg
def test_studio_synthesize_history_and_profile_flow(tmp_path):
    ref = write_wav(tmp_path / "ref.wav")
    profiles.create_profile("mine", ref, consent=True, lang="id")
    entry = synthesize_text("Halo dunia.", "id", "female", "supertonic",
                            1.0, 12, None, synth_fn=fake_synth())
    assert history.audio_path(entry["id"]).is_file()
    assert history.list_history()[0]["id"] == entry["id"]
    with pytest.raises(FileNotFoundError):
        history.audio_path("../../etc/passwd")


def test_studio_http_endpoints(tmp_path):
    server = make_server(port=0, synth_fn=fake_synth())
    thread = threading.Thread(target=server.serve_forever, daemon=True)
    thread.start()
    base = f"http://127.0.0.1:{server.server_address[1]}"
    try:
        page = urllib.request.urlopen(base + "/").read().decode()
        assert "LocalVoiceTTS Studio" in page

        def post(path, payload):
            request = urllib.request.Request(
                base + path, data=json.dumps(payload).encode(),
                headers={"Content-Type": "application/json"}, method="POST")
            return json.loads(urllib.request.urlopen(request).read())

        entry = post("/api/synthesize",
                     {"text": "Hello studio.", "lang": "en"})
        audio = urllib.request.urlopen(
            f"{base}/api/audio/{entry['id']}").read()
        assert len(audio) > 0
        voices = json.loads(urllib.request.urlopen(base + "/api/voices").read())
        assert voices["presets"] and "disclosure" in voices

        ref = write_wav(tmp_path / "ref.wav")
        created = post("/api/profiles", {
            "name": "Web Voice", "filename": "ref.wav",
            "audio_base64": base64.b64encode(ref.read_bytes()).decode(),
            "transcript": "hello", "consent": False})
        assert created["slug"] == "web-voice"
        # Cloning from a no-consent profile is refused over HTTP too.
        with pytest.raises(urllib.error.HTTPError) as excinfo:
            post("/api/synthesize",
                 {"text": "clone me", "profile": "web-voice"})
        assert excinfo.value.code == 403
    finally:
        server.shutdown()
        server.server_close()
