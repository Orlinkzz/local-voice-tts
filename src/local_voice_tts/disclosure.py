"""AI-voice disclosure text, embedded in generated audio metadata.

Publishing generated speech without disclosing that it is
machine-generated is a prohibited use under Supertonic 3's OpenRAIL-M
licence, and VoxCPM2's upstream terms likewise ask for clear AI
labelling. Long-form MP3s carry this text in their ID3 comment and in a
``DISCLOSURE.txt`` next to the audio; keep the caption/label when
publishing (see README).
"""

DISCLOSURE_EN = (
    "AI-generated voice narration (text-to-speech), created locally with "
    "LocalVoiceTTS. Label as AI-generated content when publishing."
)
DISCLOSURE_ID = (
    "Narasi suara dibuat dengan AI (text-to-speech) memakai LocalVoiceTTS. "
    "Beri label konten buatan AI saat menerbitkan."
)


def disclosure(lang: str = "en") -> str:
    return DISCLOSURE_ID if lang == "id" else DISCLOSURE_EN
