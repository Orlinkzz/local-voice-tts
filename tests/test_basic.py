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
