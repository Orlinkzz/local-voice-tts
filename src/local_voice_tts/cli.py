"""local-voice-tts CLI: local Indonesian + English TTS (Supertonic 3 + VoxCPM2).

Plain synthesis keeps the original interface::

    local-voice-tts "Halo dunia." --lang id -o hello.wav
    local-voice-tts "Halo." --lang id --profile my-voice -o clone.wav

Subcommands add the studio, long-form rendering and voice profiles::

    local-voice-tts studio                 # local web studio (localhost)
    local-voice-tts book novel.txt -o out/ # chapters -> MP3, resumable
    local-voice-tts batch a.txt b.txt -o out/
    local-voice-tts profile add my-voice --audio me.wav --consent
    local-voice-tts profile list
    local-voice-tts history
    local-voice-tts api                    # OpenAI-compatible local API
    local-voice-tts mcp                    # MCP server (stdio)
    local-voice-tts models list            # licences + download status
    local-voice-tts models download supertonic-3
"""

import argparse
import sys
from pathlib import Path

from .engines import synth
from .voices import VOICES, resolve

_SUBCOMMANDS = {"studio", "book", "batch", "profile", "history",
                "api", "mcp", "models"}


def _voice_args(p: argparse.ArgumentParser) -> None:
    p.add_argument("--lang", choices=["id", "en"], default="en")
    p.add_argument("--gender", choices=["female", "male"], default="female")
    p.add_argument("--engine", choices=["supertonic", "voxcpm", "pokka"],
                   default="supertonic",
                   help="supertonic: clean preset narration (default); "
                        "pokka: fast Rust engine, preset / cloning; "
                        "voxcpm: voice design / cloning")
    p.add_argument("--speed", type=float, default=1.0)
    p.add_argument("--steps", type=int, default=12,
                   help="Supertonic quality steps, 5 (low) to 12 (high)")
    p.add_argument("--profile",
                   help="voice profile slug for cloning (VoxCPM2, or Pokka "
                        "with --engine pokka; "
                        "profile must have recorded owner consent)")


def _profile_speaker_wav(slug: str | None) -> str | None:
    if not slug:
        return None
    from .profiles import get_profile
    return str(get_profile(slug).require_consent())


def _synth_main(argv) -> int:
    p = argparse.ArgumentParser(
        prog="local-voice-tts",
        description="Local Indonesian + English TTS: Supertonic 3 clean "
                    "preset voice (default) or VoxCPM2 design/cloning. "
                    "Subcommands: studio, book, batch, profile, history, "
                    "api, mcp, models.")
    p.add_argument("text", nargs="?", help="text to speak (or - for stdin)")
    p.add_argument("-o", "--out", default="output.wav")
    _voice_args(p)
    p.add_argument("--no-clean", action="store_true",
                   help="skip denoise/EQ cleaning of the output voice")
    p.add_argument("--speaker-wav",
                   help="voice cloning reference wav (VoxCPM2, or Pokka "
                   "with --engine pokka; use a consent profile)")
    p.add_argument("--list-voices", action="store_true")
    a = p.parse_args(argv)
    if a.list_voices:
        for v in VOICES.values():
            print(f"{v.key:10s} lang={v.lang} gender={v.gender} "
                  f"supertonic={'F1' if v.gender == 'female' else 'M1'} "
                  f"pokka={__import__('local_voice_tts.engines', fromlist=['POKKA_VOICES']).POKKA_VOICES[(v.lang, v.gender)]} "
                  f"voxcpm={v.description}")
        return 0
    text = sys.stdin.read() if a.text in (None, "-") else a.text
    if not text.strip():
        p.error("no text given")
    speaker_wav = a.speaker_wav or _profile_speaker_wav(a.profile)
    voice = resolve(a.lang, a.gender)
    out = synth(text, voice, a.out, speed=a.speed,
                speaker_wav=speaker_wav, clean=not a.no_clean,
                engine=a.engine, steps=a.steps)
    print(out)
    return 0


def _studio_main(argv) -> int:
    p = argparse.ArgumentParser(prog="local-voice-tts studio",
                                description="Local web studio (localhost "
                                            "only, stops with Ctrl+C)")
    p.add_argument("--port", type=int, default=8765)
    p.add_argument("--no-open", action="store_true",
                   help="do not open the browser automatically")
    a = p.parse_args(argv)
    from .studio import serve
    return serve(port=a.port, open_browser=not a.no_open)


def _book_main(argv, batch: bool = False) -> int:
    p = argparse.ArgumentParser(
        prog="local-voice-tts batch" if batch else "local-voice-tts book",
        description="Render manuscript(s) to per-chapter MP3s with AI "
                    "disclosure metadata; re-running resumes finished "
                    "chunks instead of starting over")
    p.add_argument("files", nargs="+" if batch else 1,
                   help="manuscript .txt/.md file(s); chapters split on "
                        "# headings or 'Chapter 1' / 'Bab 1' lines")
    p.add_argument("-o", "--out", default="audiobook-out",
                   help="output directory")
    p.add_argument("--title", help="book title for MP3 metadata")
    _voice_args(p)
    a = p.parse_args(argv)
    speaker_wav = _profile_speaker_wav(a.profile)
    options = dict(lang=a.lang, gender=a.gender, engine=a.engine,
                   speed=a.speed, steps=a.steps, speaker_wav=speaker_wav)

    def progress(chapter, chapters, index, total):
        print(f"  chapter {chapter}/{chapters} chunk {index}/{total}",
              flush=True)

    from .longform import render_batch, render_book
    if batch:
        results = render_batch(a.files, a.out, progress=progress, **options)
        failed = 0
        for result in results:
            if result["ok"]:
                print(f"{result['source']}: "
                      f"{len(result['chapters'])} chapter MP3(s) in "
                      f"{result['out_dir']}")
            else:
                failed += 1
                print(f"{result['source']}: FAILED — {result['error']}",
                      file=sys.stderr)
        return 1 if failed else 0
    source = Path(a.files[0])
    summary = render_book(source.read_text(encoding="utf-8"), a.out,
                          title=a.title or source.stem,
                          progress=progress, **options)
    for chapter in summary["chapters"]:
        print(chapter)
    print(f"chunks synthesized: {summary['chunks_synthesized']}, "
          f"reused from previous run: {summary['chunks_reused']}")
    return 0


def _profile_main(argv) -> int:
    p = argparse.ArgumentParser(
        prog="local-voice-tts profile",
        description="Voice profiles for cloning (consent required)")
    sub = p.add_subparsers(dest="action", required=True)
    add = sub.add_parser("add", help="save a reference recording")
    add.add_argument("name")
    add.add_argument("--audio", required=True,
                     help="reference recording (wav/mp3/flac/ogg/m4a)")
    add.add_argument("--transcript", default="",
                     help="what the reference recording says")
    add.add_argument("--consent", action="store_true",
                     help="record that this is your own voice or you have "
                          "the owner's permission; without it the profile "
                          "cannot be used for cloning")
    add.add_argument("--consent-note", default="")
    add.add_argument("--lang", choices=["id", "en"], default="en")
    add.add_argument("--gender", choices=["female", "male"], default="female")
    add.add_argument("--overwrite", action="store_true")
    sub.add_parser("list", help="list saved profiles")
    show = sub.add_parser("show", help="show one profile")
    show.add_argument("name")
    delete = sub.add_parser("delete", help="delete a profile")
    delete.add_argument("name")
    a = p.parse_args(argv)

    from . import profiles
    if a.action == "add":
        profile = profiles.create_profile(
            a.name, a.audio, transcript=a.transcript, consent=a.consent,
            consent_note=a.consent_note, lang=a.lang, gender=a.gender,
            overwrite=a.overwrite)
        print(f"saved profile '{profile.slug}' "
              f"(consent: {'recorded' if profile.consent else 'NOT recorded'})")
        if not profile.consent:
            print("warning: without --consent this profile cannot be "
                  "used for cloning", file=sys.stderr)
        return 0
    if a.action == "list":
        saved = profiles.list_profiles()
        if not saved:
            print("no voice profiles yet")
        for profile in saved:
            print(f"{profile.slug:20s} {profile.name} "
                  f"lang={profile.lang} gender={profile.gender} "
                  f"consent={'yes' if profile.consent else 'NO'}")
        return 0
    if a.action == "show":
        profile = profiles.get_profile(a.name)
        for key, value in profile.to_dict().items():
            print(f"{key}: {value}")
        print(f"reference_path: {profile.reference_path}")
        return 0
    profiles.delete_profile(a.name)
    print(f"deleted profile '{a.name}'")
    return 0


def _history_main(argv) -> int:
    p = argparse.ArgumentParser(prog="local-voice-tts history",
                                description="Studio generation history")
    p.add_argument("--limit", type=int, default=20)
    a = p.parse_args(argv)
    from . import history, paths
    entries = history.list_history(limit=a.limit)
    if not entries:
        print("no studio generations yet")
    for entry in entries:
        print(f"{entry['created_at']}  {entry['engine']:10s} "
              f"{entry['voice']:20s} {paths.outputs_dir() / entry['file']}")
        print(f"    {entry['text'][:100]}")
    return 0



def _api_main(argv) -> int:
    p = argparse.ArgumentParser(
        prog="local-voice-tts api",
        description="OpenAI-compatible local speech API "
                    "(POST /v1/audio/speech, localhost only, "
                    "stops with Ctrl+C)")
    p.add_argument("--port", type=int, default=8766)
    a = p.parse_args(argv)
    from .api import serve
    return serve(port=a.port)


def _mcp_main(argv) -> int:
    p = argparse.ArgumentParser(
        prog="local-voice-tts mcp",
        description="MCP server over stdio for local agents "
                    "(synthesize_speech, list_voices, list_models)")
    p.parse_args(argv)
    from .mcp import serve
    return serve()


def _models_main(argv) -> int:
    p = argparse.ArgumentParser(
        prog="local-voice-tts models",
        description="Model manager: licences, commercial-use status, "
                    "download status and size. Listing never "
                    "downloads; weights download only on the explicit "
                    "download command.")
    sub = p.add_subparsers(dest="action", required=True)
    listing = sub.add_parser("list", help="list models and status")
    listing.add_argument("--json", action="store_true")
    show = sub.add_parser("show", help="show one model")
    show.add_argument("model")
    show.add_argument("--json", action="store_true")
    download = sub.add_parser(
        "download", help="download a model's weights (explicit command)")
    download.add_argument("model")
    a = p.parse_args(argv)

    import json as _json
    from . import models as model_manager
    if a.action == "download":
        print(f"downloading {a.model} …")
        status = model_manager.download_model(a.model)
        print(f"{status['name']}: downloaded="
              f"{'yes' if status['downloaded'] else 'unknown'} "
              f"size={model_manager.human_size(status['size_bytes'])} "
              f"licence={status['licence']}")
        return 0
    if a.action == "show":
        status = model_manager.model_status(
            model_manager.resolve_model(a.model))
        if a.json:
            print(_json.dumps(status, indent=2))
        else:
            for key, value in status.items():
                print(f"{key}: {value}")
        return 0
    statuses = model_manager.list_models()
    if a.json:
        print(_json.dumps(statuses, indent=2))
        return 0
    for status in statuses:
        commercial = {
            "allowed": "commercial: allowed",
            "allowed_with_restrictions":
                "commercial: allowed with restrictions",
            "not_allowed": "NON-COMMERCIAL — do not use commercially",
        }[status["commercial_use"]]
        approx = (f"~{status['approx_download_mb']} MB download"
                  if status["approx_download_mb"] else "size varies")
        print(f"{status['id']:14s} {status['name']}")
        print(f"               licence={status['licence']}  {commercial}")
        print(f"               downloaded="
              f"{'yes' if status['downloaded'] else 'no'}  "
              f"size={model_manager.human_size(status['size_bytes'])} "
              f"({approx})  package="
              f"{'installed' if status['package_installed'] else 'missing'}")
        if not status["package_installed"]:
            print(f"               install: {status['install_hint']}")
    return 0


def main(argv=None) -> int:
    argv = list(sys.argv[1:] if argv is None else argv)
    if argv and argv[0] in _SUBCOMMANDS:
        command, rest = argv[0], argv[1:]
        try:
            if command == "studio":
                return _studio_main(rest)
            if command == "book":
                return _book_main(rest)
            if command == "batch":
                return _book_main(rest, batch=True)
            if command == "profile":
                return _profile_main(rest)
            if command == "api":
                return _api_main(rest)
            if command == "mcp":
                return _mcp_main(rest)
            if command == "models":
                return _models_main(rest)
            return _history_main(rest)
        except (FileNotFoundError, FileExistsError, PermissionError,
                ValueError) as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
    try:
        return _synth_main(argv)
    except (FileNotFoundError, PermissionError, ValueError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
