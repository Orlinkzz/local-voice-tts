"""MCP server (stdio): let local agents synthesize speech on-device.

Implements the Model Context Protocol over newline-delimited JSON-RPC
on stdin/stdout with no extra dependencies, so MCP clients (Claude
Desktop, Cursor, local agents, …) can call LocalVoiceTTS without any
cloud account. It runs only while the client keeps
``local-voice-tts mcp`` running, speaks only to that local client,
and profile cloning still requires recorded owner consent. Every
synthesis result carries the AI-voice disclosure.

Example client configuration::

    {"mcpServers": {"local-voice-tts": {
        "command": "local-voice-tts", "args": ["mcp"]}}}
"""

import json
import sys
from pathlib import Path

from . import __version__
from . import models as model_manager
from . import paths, profiles
from .api import parse_speech_request, synthesize_speech
from .disclosure import disclosure
from .voices import VOICES

_PROTOCOL_VERSION = "2024-11-05"

TOOLS = [
    {
        "name": "synthesize_speech",
        "description": "Synthesize Indonesian or English speech locally "
                       "and save it to a file. Returns the file path "
                       "and the AI-voice disclosure that must label "
                       "the audio when published. Voice-profile "
                       "cloning requires recorded owner consent.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string",
                         "description": "Text to speak (long text is "
                                        "chunked automatically)"},
                "language": {"type": "string", "enum": ["id", "en"],
                             "default": "en"},
                "gender": {"type": "string",
                           "enum": ["female", "male"],
                           "default": "female"},
                "model": {"type": "string",
                          "enum": ["supertonic-3", "voxcpm2", "pokka"],
                          "default": "supertonic-3"},
                "profile": {"type": "string",
                            "description": "Voice profile slug for "
                                           "cloning (consent required)"},
                "response_format": {
                    "type": "string",
                    "enum": ["mp3", "wav", "opus", "aac", "flac"],
                    "default": "mp3"},
                "speed": {"type": "number", "default": 1.0},
                "output_path": {"type": "string",
                                "description": "Where to save the "
                                               "audio (default: the "
                                               "local outputs folder)"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "list_voices",
        "description": "List preset voices and saved voice profiles "
                       "(with consent status).",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "list_models",
        "description": "List speech models with licence, commercial-use "
                       "status, download status and size. Listing "
                       "never downloads anything.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _tool_result(payload: dict, is_error: bool = False) -> dict:
    return {
        "content": [{"type": "text",
                     "text": json.dumps(payload, ensure_ascii=False)}],
        "structuredContent": payload,
        "isError": is_error,
    }


def call_tool(name: str, arguments: dict, synth_fn=None) -> dict:
    arguments = arguments or {}
    if name == "list_voices":
        return _tool_result({
            "presets": [{"id": v.key, "lang": v.lang, "gender": v.gender}
                        for v in VOICES.values()],
            "profiles": [
                {"slug": p.slug, "name": p.name, "lang": p.lang,
                 "gender": p.gender, "consent": p.consent}
                for p in profiles.list_profiles()],
            "disclosure": disclosure("en"),
        })
    if name == "list_models":
        return _tool_result({"models": model_manager.list_models()})
    if name == "synthesize_speech":
        request = parse_speech_request({
            "input": arguments.get("text"),
            "language": arguments.get("language", "en"),
            "gender": arguments.get("gender", "female"),
            "model": arguments.get("model", "supertonic-3"),
            "profile": arguments.get("profile"),
            "response_format": arguments.get("response_format", "mp3"),
            "speed": arguments.get("speed", 1.0),
        })
        audio, content_type, label = synthesize_speech(
            request, synth_fn=synth_fn)
        output = arguments.get("output_path")
        if output:
            out = Path(output).expanduser()
        else:
            from . import history
            _, out = history.new_output_path(
                f".{request.response_format}")
        out.parent.mkdir(parents=True, exist_ok=True)
        out.write_bytes(audio)
        return _tool_result({
            "path": str(out),
            "content_type": content_type,
            "bytes": len(audio),
            "model": request.model_id,
            "disclosure": label,
        })
    raise ValueError(f"unknown tool: {name}")


def handle_message(message: dict, synth_fn=None) -> dict | None:
    """Handle one JSON-RPC message; None means no reply (notification)."""
    method = message.get("method")
    request_id = message.get("id")
    params = message.get("params") or {}
    if request_id is None:
        return None  # notification, e.g. notifications/initialized
    try:
        if method == "initialize":
            result = {
                "protocolVersion": params.get("protocolVersion")
                                   or _PROTOCOL_VERSION,
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "local-voice-tts",
                               "version": __version__},
                "instructions": "Local Indonesian + English TTS. "
                                "Generated speech must be labelled "
                                "as AI-generated when published.",
            }
        elif method == "ping":
            result = {}
        elif method == "tools/list":
            result = {"tools": TOOLS}
        elif method == "tools/call":
            try:
                result = call_tool(params.get("name"),
                                   params.get("arguments") or {},
                                   synth_fn=synth_fn)
            except (ValueError, FileNotFoundError,
                    PermissionError) as exc:
                result = _tool_result({"error": str(exc)}, is_error=True)
        else:
            return {"jsonrpc": "2.0", "id": request_id, "error": {
                "code": -32601, "message": f"method not found: {method}"}}
    except Exception as exc:  # keep the protocol alive on tool errors
        return {"jsonrpc": "2.0", "id": request_id, "error": {
            "code": -32603, "message": str(exc)}}
    return {"jsonrpc": "2.0", "id": request_id, "result": result}


def serve(stdin=None, stdout=None, synth_fn=None) -> int:
    """Run the MCP stdio loop until the client closes stdin."""
    paths.ensure_dirs()
    stdin = stdin or sys.stdin
    stdout = stdout or sys.stdout
    for line in stdin:
        line = line.strip()
        if not line:
            continue
        try:
            message = json.loads(line)
        except ValueError:
            continue
        reply = handle_message(message, synth_fn=synth_fn)
        if reply is not None:
            stdout.write(json.dumps(reply, ensure_ascii=False) + "\n")
            stdout.flush()
    return 0
