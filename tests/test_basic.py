import sys

sys.path.insert(0, "src")
from local_voice_tts.normalize import chunk, normalize
from local_voice_tts.voices import resolve


def test_normalize_id():
    assert "en plus satu" in normalize("Masalah N+1 query", "id")
    assert "persen" in normalize("Naik 50%", "id")


def test_normalize_en():
    assert "N plus one" in normalize("The N+1 problem", "en")


def test_chunk():
    assert len(chunk("Satu. Dua. " * 60)) > 1


def test_voices_are_voxcpm2_presets():
    assert resolve("id", "female").description.startswith("(A warm adult woman")
    assert "Indonesian" in resolve("id", "male").description
    assert "English" in resolve("en", "male").description
    assert resolve("en", "female").key == "en-female"


def test_clean_chain():
    from local_voice_tts.engines import clean_filters
    chain = ",".join(clean_filters())
    assert "afftdn" in chain       # denoise
    assert "equalizer" in chain    # presence EQ
    assert "highpass" in chain


def test_cli_list_voices(capsys):
    from local_voice_tts.cli import main
    assert main(["--list-voices"]) == 0
    out = capsys.readouterr().out
    assert "id-female" in out
    assert "supertonic=F1" in out


def test_supertonic_voice_mapping():
    from local_voice_tts.engines import SUPERTONIC_VOICES
    assert SUPERTONIC_VOICES == {"female": "F1", "male": "M1"}


def test_cli_engine_choices():
    from local_voice_tts.cli import main
    try:
        main(["halo", "--engine", "bogus"])
        raise AssertionError("should reject unknown engine")
    except SystemExit as e:
        assert e.code == 2


def test_normalize_id_terbilang_rupiah_tanggal_jam():
    from local_voice_tts.normalize import terbilang
    assert terbilang(37_000) == "tiga puluh tujuh ribu"
    assert terbilang(1_500_000) == "satu juta lima ratus ribu"
    assert "tiga puluh tujuh ribu rupiah" in normalize(
        "Harga Rp37.000 per bulan", "id")
    assert "sepuluh ribu rupiah" in normalize("Rp10rb saja", "id")
    assert "dua juta lima ratus ribu rupiah" in normalize(
        "Rp2,5 juta", "id")
    out = normalize("Tanggal 28/12/2026 pukul 08.30 WIB", "id")
    assert "dua puluh delapan Desember" in out
    assert "pukul delapan lewat tiga puluh menit" in out
    assert "pukul pukul" not in out
    assert normalize("Versi 3.50 rilis", "id").startswith("Versi 3.50")


def test_pokka_voice_mapping_and_model():
    from local_voice_tts.engines import POKKA_VOICES
    from local_voice_tts.models import resolve_model
    assert POKKA_VOICES[("id", "male")] == "id"
    assert POKKA_VOICES[("en", "female")] == "en-gb-f"
    model = resolve_model("pokka")
    assert model.engine == "pokka"
    assert model.licence == "Apache-2.0"
    assert model.commercial
    assert resolve_model("bgub/pokka").id == "pokka"
