"""Text files in another code page, and UTF-16 without a byte-order mark (issue #13)."""

import subprocess
import sys

import pytest

import bookport
from bookport import markup
from bookport.errors import BookportError

RU = "Война и мир. Привет, мир! "


def cp1251_book(path):
    path.write_bytes((RU * 3).encode("cp1251"))
    return path


def written_text(path):
    return bookport.read(path).text()


def run_cli(*args):
    return subprocess.run([sys.executable, "-m", "bookport", *map(str, args)], check=False,
                          capture_output=True, text=True)


def test_convert_gives_the_reader_its_encoding(tmp_path):
    src = cp1251_book(tmp_path / "ru.txt")
    bookport.convert(src, tmp_path / "out.epub", source_encoding="cp1251")
    assert RU.strip()[:20] in written_text(tmp_path / "out.epub")


def test_convert_without_the_encoding_is_mojibake(tmp_path):
    src = cp1251_book(tmp_path / "ru.txt")
    bookport.convert(src, tmp_path / "out.epub")
    assert RU.strip()[:20] not in written_text(tmp_path / "out.epub")


def test_the_command_line_names_the_encoding(tmp_path):
    src = cp1251_book(tmp_path / "ru.txt")
    out = tmp_path / "cli.epub"
    result = run_cli(src, out, "--source-encoding", "cp1251")
    assert result.returncode == 0, result.stderr
    assert RU.strip()[:20] in written_text(out)


def test_the_command_line_without_the_flag_leaves_mojibake(tmp_path):
    src = cp1251_book(tmp_path / "ru.txt")
    out = tmp_path / "cli.epub"
    result = run_cli(src, out)
    assert result.returncode == 0, result.stderr
    assert RU.strip()[:20] not in written_text(out)


def test_a_format_without_that_reader_option_refuses_it(tmp_path):
    src = cp1251_book(tmp_path / "ru.txt")
    bookport.convert(src, tmp_path / "book.epub")
    out = tmp_path / "again.epub"
    result = run_cli(tmp_path / "book.epub", out, "--source-encoding", "cp1251")
    assert result.returncode == 1
    assert "--source-encoding is for text files (TXT); a EPUB file says its own" in result.stderr
    assert not out.exists()
    with pytest.raises(BookportError, match="source_encoding is for text files"):
        bookport.convert(tmp_path / "book.epub", out, source_encoding="cp1251")
    with pytest.raises(BookportError, match="Unknown option for EPUB: encoding"):
        bookport.read(tmp_path / "book.epub", encoding="cp1251")


def test_bomless_utf16_little_endian_has_no_nul(tmp_path):
    src = tmp_path / "u16le.txt"
    src.write_bytes((RU * 3).encode("utf-16-le"))
    text = written_text(src)
    assert "\x00" not in text
    assert RU.strip()[:20] in text


def test_bomless_utf16_big_endian_has_no_nul(tmp_path):
    src = tmp_path / "u16be.txt"
    src.write_bytes((RU * 3).encode("utf-16-be"))
    text = written_text(src)
    assert "\x00" not in text
    assert RU.strip()[:20] in text


def test_utf16_with_a_bom_still_reads(tmp_path):
    src = tmp_path / "bom.txt"
    src.write_bytes(b"\xff\xfe" + (RU * 3).encode("utf-16-le"))
    assert RU.strip()[:20] in written_text(src)


def test_plain_utf8_and_single_byte_text_are_untouched():
    assert markup.decode(b"hello world\n") == "hello world\n"
    assert markup.decode((RU * 3).encode("utf-8")) == RU * 3
    assert "\x00" not in markup.decode((RU * 3).encode("cp1251"))


def test_a_cyrillic_txt_file_is_read_by_the_reader_option(tmp_path):
    src = cp1251_book(tmp_path / "ru.txt")
    assert bookport.read(src, encoding="cp1251").text().strip() == (RU * 3).strip()


# ---- the writer's encoding is still the writer's (it was taken for the reader when the source was TXT)

UTF8_RU = "Война и мир"


@pytest.mark.parametrize("target", ["out.txt", "out.tcr"])
def test_encoding_still_reaches_the_txt_and_tcr_writers_from_a_txt_source(tmp_path, target):
    src = tmp_path / "a.txt"
    src.write_bytes(UTF8_RU.encode("utf-8"))
    out = bookport.convert(src, tmp_path / target, encoding="cp1251")
    data = out.read_bytes()
    assert UTF8_RU.encode("cp1251") in data  # written in cp1251 ...
    assert "Р’РѕР№".encode() not in data  # ... not UTF-8 read as cp1251 and written back


def test_the_two_encodings_are_separate_options(tmp_path):
    src = tmp_path / "ru.txt"
    src.write_bytes(UTF8_RU.encode("cp1251"))
    out = bookport.convert(src, tmp_path / "out.txt", source_encoding="cp1251", encoding="koi8-r")
    assert UTF8_RU.encode("koi8-r") in out.read_bytes()


def test_a_writer_without_an_encoding_still_refuses_it(tmp_path):
    src = tmp_path / "a.txt"
    src.write_bytes(UTF8_RU.encode("utf-8"))
    with pytest.raises(BookportError, match="encoding"):
        bookport.convert(src, tmp_path / "out.epub", encoding="cp1251")


# ---- UTF-16 detection

def test_nul_padded_ascii_is_not_taken_for_utf16():
    padded = b"the quick brown fox jumps over the lazy dog " * 30 + b"\0" * 100
    assert markup.bomless_utf16(padded) is None
    assert markup.decode(padded).startswith("the quick brown fox")


def test_random_ascii_with_padding_never_reads_as_utf16():
    import random
    rng = random.Random(13)
    for _ in range(300):
        body = bytes(rng.choice(b"abcdefghijklmnopqrstuvwxyz \n") for _ in range(rng.randrange(40, 2000)))
        padded = body + b"\0" * rng.randrange(8, 400)
        if len(padded) % 2:
            padded += b"\0"
        assert markup.bomless_utf16(padded) is None, padded[:40]


@pytest.mark.parametrize("codec", ["utf-16-le", "utf-16-be"])
@pytest.mark.parametrize("text", ["plain ascii text, long enough to judge. " * 4, RU * 3, "日本語のテキストです。" * 8 + "ascii too " * 4])
def test_real_utf16_is_still_recognised(codec, text):
    assert markup.bomless_utf16(text.encode(codec)) == text


# ---- a byte-order mark wins over the named encoding

def test_a_bom_wins_over_the_named_encoding(tmp_path):
    src = tmp_path / "bom.txt"
    src.write_bytes(b"\xef\xbb\xbf" + (RU * 3).encode("utf-8"))
    text = bookport.read(src, encoding="cp1251").text()
    assert RU.strip()[:20] in text and "п»ї" not in text


# ---- a mistyped encoding is the option's fault, not the file's

def test_an_unknown_encoding_is_named_not_blamed_on_the_file(tmp_path):
    src = cp1251_book(tmp_path / "ru.txt")
    with pytest.raises(BookportError, match="Unknown text encoding: 'cp9999'") as error:
        bookport.read(src, encoding="cp9999")
    assert "damaged" not in str(error.value)
    result = run_cli(src, tmp_path / "out.epub", "--source-encoding", "cp9999")
    assert result.returncode == 1
    assert "Unknown text encoding: 'cp9999'" in result.stderr and "damaged" not in result.stderr


# ---- FF FE is a UTF-16 mark only where it can't be text

def test_a_cp1251_file_starting_with_ya_yu_is_read_as_cp1251(tmp_path):
    """FF FE is "яю" in cp1251: with cp1251 named it is text, not a byte-order mark."""
    src = tmp_path / "ru.txt"
    src.write_bytes("яю — начало".encode("cp1251"))
    assert bookport.read(src, encoding="cp1251").text().strip() == "яю — начало"


def test_a_latin1_file_starting_with_y_thorn_is_read_as_latin1(tmp_path):
    src = tmp_path / "l1.txt"
    src.write_bytes("ÿþ start".encode("latin-1"))
    assert bookport.read(src, encoding="latin-1").text().strip() == "ÿþ start"


@pytest.mark.parametrize("codec", ["utf-32", "utf-32-le", "utf-32-be"])
def test_a_utf32_file_with_its_mark_is_utf32_not_utf16(tmp_path, codec):
    src = tmp_path / "u32.txt"
    data = ("\ufeff" + RU).encode(codec) if codec != "utf-32" else RU.encode("utf-32")
    src.write_bytes(data)
    assert RU.strip()[:20] in bookport.read(src, encoding="utf-32").text()
    assert RU.strip()[:20] in bookport.read(src, encoding="utf-16").text()  # the UTF-32 mark wins over UTF-16


def test_a_utf16_mark_still_wins_over_a_multibyte_encoding(tmp_path):
    src = tmp_path / "u16.txt"
    src.write_bytes(b"\xff\xfe" + RU.encode("utf-16-le"))
    assert RU.strip()[:20] in bookport.read(src, encoding="utf-8").text()
    assert RU.strip()[:20] in bookport.read(src, encoding="cp932").text()


def test_the_refusal_names_the_option_the_api_caller_used(tmp_path):
    src = cp1251_book(tmp_path / "ru.txt")
    bookport.convert(src, tmp_path / "book.epub")
    with pytest.raises(BookportError, match="^source_encoding is for text files"):
        bookport.convert(tmp_path / "book.epub", tmp_path / "again.epub", source_encoding="cp1251")
