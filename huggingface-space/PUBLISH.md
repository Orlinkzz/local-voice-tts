# Publish to Hugging Face (exact steps, account owner)
1. Create account at huggingface.co (username suggestion: orlinkzz), verify email.
2. Settings > Access Tokens > New token, role Write. Do not paste it in chat.
3. New Space: name local-voice-tts, SDK Gradio, hardware CPU basic (free).
4. Upload contents of this folder (app.py, requirements.txt, README.md, samples/).
   Or: git clone https://huggingface.co/spaces/<user>/local-voice-tts, copy files, push.
5. Wait build; samples tab works immediately, synthesis tab needs model download
   on first use and may be slow on free CPU.
