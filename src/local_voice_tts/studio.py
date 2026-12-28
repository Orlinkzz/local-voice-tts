"""Local web studio: synthesize, listen, download, manage voice profiles.

Standard library only, no build step, and deliberately localhost-only:
the server refuses non-loopback binds and foreign Host headers, has no
authentication, and runs only while you keep ``local-voice-tts studio``
running in your terminal. Nothing is exposed to your network.
"""

import base64
import json
import mimetypes
import re
import tempfile
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import unquote, urlparse

from . import history, paths, profiles
from . import models as model_manager
from .disclosure import disclosure
from .normalize import chunk as split_chunks
from .voices import VOICES, resolve

_LOOPBACK = {"127.0.0.1", "localhost", "::1"}


def synthesize_text(text: str, lang: str, gender: str, engine: str,
                   speed: float, steps: int,
                   profile_slug: str | None, synth_fn=None) -> dict:
    """Synthesize (chunking long text), save to outputs, index history."""
    text = text.strip()
    if not text:
        raise ValueError("no text given")
    voice_label = f"{lang}-{gender}"
    speaker_wav = None
    if profile_slug:
        profile = profiles.get_profile(profile_slug)
        speaker_wav = str(profile.require_consent())  # refuses w/o consent
        lang, gender = profile.lang, profile.gender
        if engine not in ("pokka", "voxcpm"):
            engine = "voxcpm"  # cloning needs a cloning engine
        voice_label = f"profile:{profile.slug}"
    voice = resolve(lang, gender)
    if synth_fn is None:
        from .engines import synth

        def synth_fn(piece, v, out):
            return synth(piece, v, out, speed=speed,
                         speaker_wav=speaker_wav, engine=engine, steps=steps)

    entry_id, out = history.new_output_path(".wav")
    pieces = split_chunks(text)
    if len(pieces) == 1:
        synth_fn(pieces[0], voice, out)
    else:
        from .longform import _merge_mp3, _silence
        with tempfile.TemporaryDirectory() as td:
            parts = []
            for index, piece in enumerate(pieces, start=1):
                part = Path(td) / f"part-{index:03d}.wav"
                synth_fn(piece, voice, part)
                parts.append(part)
            # Merge to MP3, then keep the history entry as that MP3.
            mp3 = out.with_suffix(".mp3")
            _merge_mp3(parts, mp3, "LocalVoiceTTS studio", lang)
            out = mp3
    return history.record(entry_id, out.name, text, lang, gender,
                          engine, voice_label)


class _Handler(BaseHTTPRequestHandler):
    server_version = "LocalVoiceTTSStudio/1"
    synth_fn = None  # injectable for tests
    model_downloader = None  # injectable for tests

    def log_message(self, *args):  # keep the terminal quiet
        pass

    # -- helpers ------------------------------------------------------
    def _host_ok(self) -> bool:
        host = (self.headers.get("Host") or "").rsplit(":", 1)[0]
        return host.strip("[]").lower() in _LOOPBACK

    def _send(self, code: int, body: bytes,
              content_type: str = "application/json") -> None:
        self.send_response(code)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, code: int, payload) -> None:
        self._send(code, json.dumps(payload).encode("utf-8"))

    def _body_json(self) -> dict:
        length = int(self.headers.get("Content-Length") or 0)
        if length > 64 * 1024 * 1024:
            raise ValueError("request too large")
        return json.loads(self.rfile.read(length) or b"{}")

    # -- routes -------------------------------------------------------
    def do_GET(self):
        if not self._host_ok():
            return self._json(403, {"error": "localhost only"})
        path = urlparse(self.path).path
        try:
            if path == "/":
                return self._send(200, _PAGE.encode("utf-8"),
                                  "text/html; charset=utf-8")
            if path == "/api/voices":
                return self._json(200, {
                    "presets": [
                        {"key": v.key, "lang": v.lang, "gender": v.gender}
                        for v in VOICES.values()],
                    "profiles": [
                        {**p.to_dict(), "reference": p.reference}
                        for p in profiles.list_profiles()],
                    "disclosure": {"en": disclosure("en"),
                                   "id": disclosure("id")},
                })
            if path == "/api/models":
                return self._json(200, model_manager.list_models())
            if path == "/api/history":
                return self._json(200, history.list_history())
            match = re.fullmatch(r"/api/audio/([\w-]+)", path)
            if match:
                audio = history.audio_path(match.group(1))
                kind = mimetypes.guess_type(audio.name)[0] or "audio/wav"
                return self._send(200, audio.read_bytes(), kind)
            return self._json(404, {"error": "not found"})
        except FileNotFoundError as exc:
            return self._json(404, {"error": str(exc)})
        except Exception as exc:
            return self._json(500, {"error": str(exc)})

    def do_POST(self):
        if not self._host_ok():
            return self._json(403, {"error": "localhost only"})
        path = urlparse(self.path).path
        try:
            data = self._body_json()
            if path == "/api/synthesize":
                entry = synthesize_text(
                    text=str(data.get("text", "")),
                    lang=data.get("lang", "en"),
                    gender=data.get("gender", "female"),
                    engine=data.get("engine", "supertonic"),
                    speed=float(data.get("speed", 1.0)),
                    steps=int(data.get("steps", 12)),
                    profile_slug=data.get("profile") or None,
                    synth_fn=self.synth_fn)
                return self._json(200, entry)
            if path == "/api/profiles":
                return self._json(200, self._create_profile(data).to_dict())
            match = re.fullmatch(r"/api/models/([\w.-]+)/download", path)
            if match:
                # Explicit user click in the studio: download weights.
                return self._json(200, model_manager.download_model(
                    unquote(match.group(1)),
                    downloader=self.model_downloader))
            return self._json(404, {"error": "not found"})
        except PermissionError as exc:
            return self._json(403, {"error": str(exc)})
        except (ValueError, FileNotFoundError, FileExistsError) as exc:
            return self._json(400, {"error": str(exc)})
        except Exception as exc:
            return self._json(500, {"error": str(exc)})

    def _create_profile(self, data: dict):
        audio_b64 = data.get("audio_base64") or ""
        filename = Path(str(data.get("filename", "reference.wav"))).name
        if not audio_b64:
            raise ValueError("reference audio is required")
        with tempfile.TemporaryDirectory() as td:
            tmp = Path(td) / filename
            tmp.write_bytes(base64.b64decode(audio_b64, validate=True))
            return profiles.create_profile(
                name=str(data.get("name", "")), audio=tmp,
                transcript=str(data.get("transcript", "")),
                consent=bool(data.get("consent")),
                consent_note=str(data.get("consent_note", "")),
                lang=data.get("lang", "en"),
                gender=data.get("gender", "female"),
                overwrite=bool(data.get("overwrite")))

    def do_DELETE(self):
        if not self._host_ok():
            return self._json(403, {"error": "localhost only"})
        match = re.fullmatch(r"/api/profiles/([\w-]+)",
                             urlparse(self.path).path)
        if not match:
            return self._json(404, {"error": "not found"})
        try:
            profiles.delete_profile(unquote(match.group(1)))
            return self._json(200, {"ok": True})
        except FileNotFoundError as exc:
            return self._json(404, {"error": str(exc)})


def make_server(port: int = 8765, host: str = "127.0.0.1",
                synth_fn=None, model_downloader=None) -> ThreadingHTTPServer:
    if host not in _LOOPBACK:
        raise ValueError(
            "the studio is localhost-only by design; "
            f"refusing to bind {host!r}")
    paths.ensure_dirs()
    handler = type("StudioHandler", (_Handler,), {
        "synth_fn": staticmethod(synth_fn) if synth_fn else None,
        "model_downloader": (staticmethod(model_downloader)
                             if model_downloader else None)})
    return ThreadingHTTPServer((host, port), handler)


def serve(port: int = 8765, open_browser: bool = True) -> int:
    server = make_server(port=port)
    url = f"http://127.0.0.1:{server.server_address[1]}/"
    print(f"LocalVoiceTTS studio: {url}  (localhost only, Ctrl+C to stop)")
    print(f"Data directory: {paths.data_dir()}")
    if open_browser:
        threading.Timer(0.5, lambda: __import__("webbrowser").open(url)).start()
    try:
        server.serve_forever()
    except KeyboardInterrupt:
        print("\nstudio stopped")
    finally:
        server.server_close()
    return 0


_PAGE = """<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>LocalVoiceTTS Studio</title>
<style>
body{font-family:system-ui,sans-serif;margin:2rem auto;max-width:880px;
padding:0 1rem;line-height:1.45;color:#1c1c1e;background:#fafafa}
h1{font-size:1.4rem} h2{font-size:1.05rem;margin-top:2rem}
textarea{width:100%;min-height:9rem;box-sizing:border-box;padding:.6rem}
label{display:block;margin:.6rem 0 .2rem;font-weight:600}
select,input[type=text]{padding:.4rem;max-width:100%}
.row{display:flex;gap:1rem;flex-wrap:wrap}.row>div{flex:1;min-width:160px}
button{padding:.55rem 1.1rem;border:0;border-radius:.5rem;background:#1c1c1e;
color:#fff;cursor:pointer;margin-top:1rem}button:disabled{opacity:.5}
.card{background:#fff;border:1px solid #e2e2e2;border-radius:.7rem;
padding:1rem;margin:.6rem 0}.muted{color:#666;font-size:.9rem}
audio{width:100%;margin-top:.4rem}.err{color:#b00020;white-space:pre-wrap}
</style></head><body>
<h1>LocalVoiceTTS Studio</h1>
<p class="muted">Local only — this page talks to your own machine.
Generated speech must be labelled as AI-generated when published.</p>

<label for="text">Text (long text is chunked automatically)</label>
<textarea id="text" placeholder="Type or paste narration…"></textarea>
<div class="row">
 <div><label>Language</label><select id="lang">
  <option value="en">English</option><option value="id">Indonesian</option>
 </select></div>
 <div><label>Voice</label><select id="gender">
  <option value="female">Female</option><option value="male">Male</option>
 </select></div>
 <div><label>Engine</label><select id="engine">
  <option value="supertonic">Supertonic 3 (preset, clean)</option>
  <option value="pokka">Pokka (fast, preset / cloning)</option>
  <option value="voxcpm">VoxCPM2 (design / cloning)</option>
 </select></div>
 <div><label>Voice profile (cloning)</label>
  <select id="profile"><option value="">— none —</option></select></div>
</div>
<button id="go">Generate</button>
<p id="status" class="muted"></p><p id="error" class="err"></p>
<div id="result"></div>

<h2>Voice profiles</h2>
<div id="profiles"></div>
<div class="card">
 <label>New profile name</label><input type="text" id="p-name">
 <label>Reference recording (wav/mp3/flac/ogg/m4a)</label>
 <input type="file" id="p-audio" accept="audio/*">
 <label>Transcript of the recording</label>
 <input type="text" id="p-transcript" style="width:100%">
 <label style="font-weight:400"><input type="checkbox" id="p-consent">
  This is my own voice, or I have the owner's permission to clone it.
  (Without this, the profile cannot be used for cloning.)</label>
 <button id="p-add">Save profile</button>
</div>

<h2>Models</h2>
<p class="muted">Licence and commercial-use status for every model.
Weights download only when you click Download.</p>
<div id="models"></div>

<h2>History</h2>
<div id="history"></div>

<script>
const $=id=>document.getElementById(id);
async function api(path,opts){const r=await fetch(path,opts);
 const d=await r.json().catch(()=>({}));
 if(!r.ok)throw new Error(d.error||r.status);return d;}
function entryHtml(e){return `<div class="card"><div class="muted">
 ${e.created_at} · ${e.engine} · ${e.voice} · ${e.lang}</div>
 <div>${e.text.replace(/</g,"&lt;")}</div>
 <audio controls src="/api/audio/${e.id}"></audio>
 <a href="/api/audio/${e.id}" download="${e.file}">Download</a></div>`;}
async function refresh(){
 const v=await api("/api/voices");
 $("profile").innerHTML='<option value="">— none —</option>'+v.profiles.map(
  p=>`<option value="${p.slug}">${p.name}${p.consent?"":" (no consent)"}</option>`).join("");
 $("profiles").innerHTML=v.profiles.length?v.profiles.map(p=>
  `<div class="card"><b>${p.name}</b> <span class="muted">${p.slug} ·
   ${p.lang}/${p.gender} · consent: ${p.consent?"recorded":"NOT recorded"}</span>
   <div class="muted">${(p.transcript||"").replace(/</g,"&lt;")}</div>
   <button onclick="delProfile('${p.slug}')">Delete</button></div>`).join("")
  :'<p class="muted">No profiles yet.</p>';
 const ms=await api("/api/models");
 $("models").innerHTML=ms.map(m=>`<div class="card"><b>${m.name}</b>
  <span class="muted">${m.id} · licence ${m.licence} · ${
   m.commercial_use==="not_allowed"
    ?"<b>NON-COMMERCIAL — do not use commercially</b>"
    :"commercial: "+m.commercial_use.replaceAll("_"," ")}</span>
  <div class="muted">${m.description}</div>
  <div class="muted">Downloaded: ${m.downloaded?"yes":"no"}${
   m.size_bytes?" · "+(m.size_bytes/1048576).toFixed(1)+" MB":""}${
   m.approx_download_mb?" · ~"+m.approx_download_mb+" MB download":""}
   · package: ${m.package_installed?"installed":"missing ("+m.install_hint+")"}</div>
  <div class="muted">${m.licence_note}</div>
  ${m.commercial?`<button onclick="downloadModel('${m.id}')">Download weights</button>`:""}
  </div>`).join("");
 const h=await api("/api/history");
 $("history").innerHTML=h.length?h.map(entryHtml).join("")
  :'<p class="muted">Nothing generated yet.</p>';}
async function downloadModel(id){$("error").textContent="";
 $("status").textContent="Downloading "+id+"… this can take a while.";
 try{await api("/api/models/"+id+"/download",{method:"POST",
  headers:{"Content-Type":"application/json"},body:"{}"});
  $("status").textContent="Download finished.";refresh();}
 catch(err){$("error").textContent=err.message;$("status").textContent="";}}
async function delProfile(slug){await api("/api/profiles/"+slug,{method:"DELETE"});
 refresh();}
$("go").onclick=async()=>{$("go").disabled=true;$("error").textContent="";
 $("status").textContent="Generating locally… long text takes a while.";
 try{const e=await api("/api/synthesize",{method:"POST",
  headers:{"Content-Type":"application/json"},body:JSON.stringify({
   text:$("text").value,lang:$("lang").value,gender:$("gender").value,
   engine:$("engine").value,profile:$("profile").value||null})});
  $("result").innerHTML=entryHtml(e);$("status").textContent="Done.";
  refresh();}
 catch(err){$("error").textContent=err.message;$("status").textContent="";}
 $("go").disabled=false;};
$("p-add").onclick=async()=>{$("error").textContent="";
 const f=$("p-audio").files[0];if(!f){$("error").textContent="Pick a reference recording first.";return;}
 const buf=new Uint8Array(await f.arrayBuffer());let bin="";
 buf.forEach(b=>bin+=String.fromCharCode(b));
 try{await api("/api/profiles",{method:"POST",
  headers:{"Content-Type":"application/json"},body:JSON.stringify({
   name:$("p-name").value,filename:f.name,audio_base64:btoa(bin),
   transcript:$("p-transcript").value,consent:$("p-consent").checked,
   lang:$("lang").value,gender:$("gender").value})});refresh();}
 catch(err){$("error").textContent=err.message;}};
refresh();
</script></body></html>
"""
