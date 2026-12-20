"""Light text normalization so TTS reads symbols/numbers naturally."""
import re

_ID = [
    (r"N\+1", "en plus satu"), (r"\bAPI\b", "a pe i"), (r"\bSQL\b", "es ku el"),
    (r"\bCPU\b", "se pe u"), (r"\bRAM\b", "ram"), (r"\bURL\b", "u er el"),
    (r"Rp\s?([\d.]+)", r"\1 rupiah"), (r"(\d+)%", r"\1 persen"),
    (r"(\d+)\s?ms\b", r"\1 milidetik"), (r"(\d+)\s?s\b", r"\1 detik"),
    (r"&", " dan "), (r"\+", " plus "), (r"=", " sama dengan "),
]
_EN = [
    (r"N\+1", "N plus one"), (r"\bAPI\b", "A P I"), (r"\bSQL\b", "S Q L"),
    (r"(\d+)%", r"\1 percent"), (r"(\d+)\s?ms\b", r"\1 milliseconds"),
    (r"&", " and "), (r"\+", " plus "), (r"=", " equals "),
]


def normalize(text: str, lang: str) -> str:
    for pat, rep in (_ID if lang == "id" else _EN):
        text = re.sub(pat, rep, text)
    text = re.sub(r"\s+", " ", text).strip()
    if text and text[-1] not in ".!?":
        text += "."
    return text


def chunk(text: str, max_chars: int = 280) -> list[str]:
    """Split long text into sentence chunks."""
    parts = re.split(r"(?<=[.!?])\s+", text)
    out, cur = [], ""
    for p in parts:
        if len(cur) + len(p) + 1 <= max_chars:
            cur = (cur + " " + p).strip()
        else:
            if cur:
                out.append(cur)
            cur = p
    if cur:
        out.append(cur)
    return out
