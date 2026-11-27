import pytest

from editai.core.paths import (PathValidationError, is_within, media_kind_from_extension,
                               safe_folder_name, validate_media_path)


def test_kind_from_extension(tmp_path):
    assert media_kind_from_extension(tmp_path / "a.MP4") == "video"
    assert media_kind_from_extension(tmp_path / "a.flac") == "audio"
    assert media_kind_from_extension(tmp_path / "a.txt") is None


@pytest.mark.parametrize("bad", ["", "   ", "a\x00b"])
def test_validate_rejects_empty_or_nul(bad):
    with pytest.raises(PathValidationError):
        validate_media_path(bad)


def test_validate_missing_dir_and_unsupported(tmp_path):
    with pytest.raises(PathValidationError):
        validate_media_path(tmp_path / "nope.mp4")
    with pytest.raises(PathValidationError):
        validate_media_path(tmp_path)
    t = tmp_path / "x.txt"
    t.write_text("x")
    with pytest.raises(PathValidationError, match="未対応"):
        validate_media_path(t)


def test_validate_ok(tmp_path):
    f = tmp_path / "clip.mov"
    f.write_bytes(b"x")
    assert validate_media_path(str(f)) == f.resolve()


def test_safe_folder_name():
    assert safe_folder_name('a<b>:c"d/e\\f|g?h*') == "a_b__c_d_e_f_g_h_"
    assert safe_folder_name("CON") == "_CON"
    assert safe_folder_name("  ...  ") == "project"
    assert safe_folder_name("マイクラ実況 #12") == "マイクラ実況 #12"


def test_is_within(tmp_path):
    assert is_within(tmp_path / "a" / "b", tmp_path)
    assert not is_within(tmp_path, tmp_path / "a")
