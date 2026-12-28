"""LocalVoiceTTS Hugging Face Space: listen to samples, optional live synth."""
import os, subprocess, tempfile
import gradio as gr

SAMPLES = [
    ("Supertonic 3 F1 — Indonesian female (default)", "samples/supertonic-f1-id-female.mp3"),
    ("Supertonic 3 F1 — English female", "samples/supertonic-f1-en-female.mp3"),
    ("Pokka preset id — Indonesian male", "samples/pokka-id-male.mp3"),
    ("Pokka en-gb-f reading Indonesian (no ID female preset)", "samples/pokka-female-id-text.mp3"),
    ("VoxCPM2 — Indonesian female (design/cloning engine)", "samples/voxcpm2-id-female.mp3"),
]

def synth(text, engine, lang, gender):
    text = (text or "").strip()[:500]
    if not text:
        raise gr.Error("Enter text first (max 500 chars).")
    out = os.path.join(tempfile.mkdtemp(), "out.mp3")
    cmd = ["local-voice-tts", text, "--engine", engine, "--lang", lang,
           "--gender", gender, "-o", out]
    r = subprocess.run(cmd, capture_output=True, text=True, timeout=900)
    if r.returncode != 0 or not os.path.exists(out):
        raise gr.Error("Synthesis unavailable on this Space tier. "
                       "Run locally: pip install git+https://github.com/Orlinkzz/local-voice-tts")
    return out

with gr.Blocks(title="LocalVoiceTTS") as demo:
    gr.Markdown("# LocalVoiceTTS\nLocal, offline Indonesian + English TTS. "
                "Three engines: Supertonic 3 (default), Pokka, VoxCPM2. "
                "[GitHub](https://github.com/Orlinkzz/local-voice-tts)")
    with gr.Tab("Listen to samples"):
        for label, path in SAMPLES:
            gr.Audio(path, label=label, interactive=False)
        gr.Markdown("Same Indonesian script across engines. Pokka ships one "
                    "Indonesian preset (male); the female Pokka sample uses an "
                    "English preset reading Indonesian. Clean Indonesian female "
                    "is Supertonic F1. VoxCPM2 is for voice design/cloning with consent.")
    with gr.Tab("Try synthesis"):
        text = gr.Textbox(label="Text", lines=3, max_length=500,
                          value="Server kencang tidak menolong kalau query-nya boros.")
        engine = gr.Radio(["supertonic", "pokka"], value="supertonic", label="Engine")
        lang = gr.Radio(["id", "en"], value="id", label="Language")
        gender = gr.Radio(["female", "male"], value="female", label="Gender")
        btn = gr.Button("Synthesize")
        audio = gr.Audio(label="Result")
        btn.click(synth, [text, engine, lang, gender], audio)

if __name__ == "__main__":
    demo.launch()
