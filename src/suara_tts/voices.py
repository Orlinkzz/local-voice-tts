"""VoxCPM2 voice presets: language + gender, designed from a description."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Voice:
    key: str
    lang: str    # "id" | "en"
    gender: str  # "female" | "male"

    @property
    def description(self) -> str:
        who = "woman" if self.gender == "female" else "man"
        lang = "Indonesian" if self.lang == "id" else "English"
        return f"(A warm adult {who}, clear {lang} narration, natural pace)"


VOICES = {
    "id-female": Voice("id-female", "id", "female"),
    "id-male": Voice("id-male", "id", "male"),
    "en-female": Voice("en-female", "en", "female"),
    "en-male": Voice("en-male", "en", "male"),
}

DEFAULTS = {("id", "female"): "id-female", ("id", "male"): "id-male",
            ("en", "female"): "en-female", ("en", "male"): "en-male"}


def resolve(lang: str, gender: str) -> Voice:
    try:
        return VOICES[DEFAULTS[(lang, gender)]]
    except KeyError:
        raise ValueError(f"unsupported lang/gender: {lang}/{gender}") from None
