import subprocess

from conftest import TINY_JPEG, needs_ffmpeg
from mutagen.flac import FLAC
from mutagen.wave import WAVE

from spoti_dl.convert import build_ffmpeg_args, convert, probe
from spoti_dl.tagger import riff_info, tag_file


def test_tag_wav_id3(wav_file, track):
    tag_file(wav_file, track, TINY_JPEG)
    tags = WAVE(wav_file).tags
    assert str(tags["TIT2"]) == "Persiana Americana"
    assert str(tags["TPE1"]) == "Soda Stereo"
    assert str(tags["TALB"]) == "Signos"
    assert str(tags["TRCK"]) == "3/8"
    assert str(tags["TSRC"]) == "ARF038600003"
    apic = tags.getall("APIC")
    assert len(apic) == 1 and apic[0].data == TINY_JPEG and apic[0].mime == "image/jpeg"


def test_tag_wav_is_idempotent(wav_file, track):
    tag_file(wav_file, track, TINY_JPEG)
    tag_file(wav_file, track, TINY_JPEG)
    assert len(WAVE(wav_file).tags.getall("APIC")) == 1


def test_riff_info(track):
    info = riff_info(track)
    assert info["date"] == "1986" and info["track"] == "3" and info["album"] == "Signos"


def test_ffmpeg_args_wav24(tmp_path):
    args = build_ffmpeg_args(tmp_path / "a.opus", tmp_path / "a.wav", "wav", 24, {"title": "X"})
    assert "pcm_s24le" in args and "title=X" in args and "-ar" not in args


@needs_ffmpeg
def test_convert_and_tag_flac(wav_file, track, tmp_path):
    out = convert(wav_file, tmp_path / "out.flac", "flac", 16)
    assert probe(out)["codec_name"] == "flac"
    tag_file(out, track, TINY_JPEG)
    f = FLAC(out)
    assert f["TITLE"] == ["Persiana Americana"] and len(f.pictures) == 1


@needs_ffmpeg
def test_convert_wav_keeps_riff_and_id3(wav_file, track, tmp_path):
    out = convert(wav_file, tmp_path / "out.wav", "wav", 16, riff_info(track))
    tag_file(out, track, TINY_JPEG)
    raw = out.read_bytes()
    assert b"LIST" in raw and b"INFO" in raw and b"id3 " in raw
    fmt = subprocess.run(["ffprobe", "-v", "error", "-show_entries", "format_tags=title",
                          "-of", "csv=p=0", str(out)], capture_output=True, text=True)  # fmt: skip
    assert "Persiana Americana" in fmt.stdout
