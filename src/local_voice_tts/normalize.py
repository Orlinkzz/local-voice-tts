"""Light text normalization so TTS reads symbols/numbers naturally.

Indonesian rules are written for this project: cardinal numbers
(terbilang), rupiah amounts, calendar dates and clock times are
spelled out so engines pronounce them the way an Indonesian narrator
would, instead of digit-by-digit.
"""
import re

_ONES = ["nol", "satu", "dua", "tiga", "empat", "lima", "enam",
         "tujuh", "delapan", "sembilan", "sepuluh", "sebelas"]
_SCALES = [(10**12, "triliun"), (10**9, "miliar"), (10**6, "juta"),
           (10**3, "ribu")]


def terbilang(n: int) -> str:
    """Indonesian cardinal number words for 0 <= n < 10**15."""
    if n < 0:
        return "minus " + terbilang(-n)
    if n < 12:
        return _ONES[n]
    if n < 20:
        return _ONES[n - 10] + " belas"
    if n < 100:
        return (_ONES[n // 10] + " puluh"
                + ("" if n % 10 == 0 else " " + _ONES[n % 10]))
    if n < 200:
        return "seratus" + ("" if n == 100 else " " + terbilang(n - 100))
    if n < 1000:
        return (_ONES[n // 100] + " ratus"
                + ("" if n % 100 == 0 else " " + terbilang(n % 100)))
    for value, name in _SCALES:
        if n >= value:
            head, rest = divmod(n, value)
            prefix = "seribu" if (value == 1000 and head == 1) \
                else terbilang(head) + " " + name
            return prefix + ("" if rest == 0 else " " + terbilang(rest))
    return str(n)  # pragma: no cover - unreachable for sane inputs


_MONTHS_ID = ["", "Januari", "Februari", "Maret", "April", "Mei",
              "Juni", "Juli", "Agustus", "September", "Oktober",
              "November", "Desember"]


def _id_number(match: re.Match) -> str:
    raw = match.group(0)
    if "," in raw:  # decimal comma: 3,5 -> tiga koma lima
        whole, frac = raw.split(",", 1)
        digits = " ".join(_ONES[int(d)] for d in frac if d.isdigit())
        return f"{terbilang(int(whole.replace('.', '')))} koma {digits}"
    return terbilang(int(raw.replace(".", "")))


def _normalize_id(text: str) -> str:
    # Dates first: 28/12/2026, 28-12-2026, 2026-12-28
    def dmy(m):
        day, month, year = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 1 <= month <= 12 and 1 <= day <= 31:
            return (f"{terbilang(day)} {_MONTHS_ID[month]} "
                    f"{terbilang(year)}")
        return m.group(0)

    def ymd(m):
        year, month, day = int(m.group(1)), int(m.group(2)), int(m.group(3))
        if 1 <= month <= 12 and 1 <= day <= 31:
            return (f"{terbilang(day)} {_MONTHS_ID[month]} "
                    f"{terbilang(year)}")
        return m.group(0)

    text = re.sub(r"\b(\d{4})-(\d{1,2})-(\d{1,2})\b", ymd, text)
    text = re.sub(r"\b(\d{1,2})[/-](\d{1,2})[/-](\d{4})\b", dmy, text)
    # Clock times: 08.30 / 08:30, optional WIB/WITA/WIT kept as letters
    def clock(m):
        hour, minute = int(m.group(1)), int(m.group(2))
        if hour > 23 or minute > 59:
            return m.group(0)
        out = f"pukul {terbilang(hour)}"
        if minute:
            out += f" lewat {terbilang(minute)} menit"
        return out

    text = re.sub(r"\b(?:([01]\d|2[0-3])\.|([01]?\d|2[0-3]):)([0-5]\d)\b",
                  lambda m: clock(type("M", (), {"group": lambda self, i, m=m: (m.group(1) or m.group(2)) if i == 1 else m.group(3) if i == 2 else m.group(0)})()), text)
    text = text.replace("pukul pukul", "pukul")
    # Rupiah: Rp1.500.000 / Rp 37.000 / Rp10rb / Rp2,5 juta
    def rupiah(m):
        amount = m.group(1)
        suffix = (m.group(2) or "").lower() if m.lastindex and m.lastindex >= 2 else ""
        if suffix in ("rb", "ribu"):
            return terbilang(int(amount.replace(".", "")) * 1000) + " rupiah"
        if suffix == "juta":
            value = float(amount.replace(".", "").replace(",", "."))
            return terbilang(int(value * 1_000_000)) + " rupiah"
        if suffix == "miliar":
            value = float(amount.replace(".", "").replace(",", "."))
            return terbilang(int(value * 1_000_000_000)) + " rupiah"
        return _id_number_from(amount) + " rupiah"

    text = re.sub(r"Rp\.?\s?([\d.,]+)\s*(rb|ribu|juta|miliar)\b",
                  rupiah, text, flags=re.IGNORECASE)
    text = re.sub(r"Rp\.?\s?([\d.,]+)\b", rupiah, text,
                  flags=re.IGNORECASE)
    # Percent and units before bare numbers
    text = re.sub(r"([\d.,]+)\s?%",
                  lambda m: _id_number_from(m.group(1)) + " persen", text)
    text = re.sub(r"([\d.,]+)\s?ms\b",
                  lambda m: _id_number_from(m.group(1)) + " milidetik", text)
    # Bare numbers (thousand dots / decimal comma / plain integers).
    # Skip numbers glued to letters (model names like F1, 4o) and
    # version-like strings handled above.
    text = re.sub(r"(?<![\w.])\d{1,3}(?:\.\d{3})+(?:,\d+)?(?![\w])",
                  _id_number, text)
    text = re.sub(r"(?<![\w.])\d+,\d+(?![\w.])", _id_number, text)
    text = re.sub(r"(?<![\w.])\d+(?![\w.])", _id_number, text)
    return text


def _id_number_from(raw: str) -> str:
    raw = raw.strip(".,")
    if not raw:
        return raw
    if "," in raw:
        whole, frac = raw.split(",", 1)
        digits = " ".join(_ONES[int(d)] for d in frac if d.isdigit())
        return f"{terbilang(int(whole.replace('.', '') or 0))} koma {digits}"
    return terbilang(int(raw.replace(".", "")))


_ID = [
    (r"N\+1", "en plus satu"), (r"\bAPI\b", "a pe i"), (r"\bSQL\b", "es ku el"),
    (r"\bCPU\b", "se pe u"), (r"\bRAM\b", "ram"), (r"\bURL\b", "u er el"),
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
    if lang == "id":
        text = _normalize_id(text)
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
