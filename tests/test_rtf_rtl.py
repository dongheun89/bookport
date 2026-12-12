r"""A paragraph's direction in RTF: written as \rtlpar, read back as dir="rtl"."""

from bookport import Book, Metadata
from bookport.fmt import rtf

HE = "שלום עולם"


def book_with(body):
    book = Book(Metadata(title="Direction", authors=["A"], language="he"))
    book.add(
        "c.xhtml",
        '<?xml version="1.0"?><html xmlns="http://www.w3.org/1999/xhtml">'
        f"<head><title>t</title></head><body>{body}</body></html>",
        spine=True,
    )
    return book


def paragraph_rtf(source, text):
    text_at = source.index(text)
    start = source.rindex(r"\pard", 0, text_at)
    end = source.index(r"\par", text_at) + len(r"\par")
    return source[start:end]


def html_of(book):
    return "".join(resource.data.decode() for _item, resource in book.documents())


def test_an_rtl_paragraph_is_written_as_rtlpar():
    source = rtf.to_rtf(book_with('<p dir="rtl">RTL TEXT</p>'))
    paragraph = paragraph_rtf(source, "RTL TEXT")

    assert r"\rtlpar" in paragraph
    assert r"\qr" in paragraph


def test_an_rtl_paragraph_can_be_explicitly_left_aligned():
    source = rtf.to_rtf(book_with('<p dir="rtl" style="text-align: left">RTL TEXT</p>'))
    paragraph = paragraph_rtf(source, "RTL TEXT")

    assert r"\rtlpar" in paragraph
    assert r"\ql" in paragraph
    assert r"\qr" not in paragraph


def test_its_neighbour_stays_left_to_right():
    source = rtf.to_rtf(book_with('<p dir="rtl">RTL TEXT</p><p>LTR TEXT</p>'))

    assert r"\rtlpar" in paragraph_rtf(source, "RTL TEXT")
    assert r"\rtlpar" not in paragraph_rtf(source, "LTR TEXT")


def test_css_direction_and_inheritance_are_kept():
    source = rtf.to_rtf(
        book_with('<div style="direction: rtl"><p>INHERITED</p></div>')
    )

    assert r"\rtlpar" in paragraph_rtf(source, "INHERITED")


def test_right_alignment_alone_is_not_direction():
    source = rtf.to_rtf(book_with('<p style="text-align: right">ALIGNED</p>'))
    paragraph = paragraph_rtf(source, "ALIGNED")

    assert r"\qr" in paragraph
    assert r"\rtlpar" not in paragraph


def test_rtlpar_is_read_as_an_rtl_paragraph():
    source = (
        rb"{\rtf1\ansi\pard\rtlpar\u1513?\u1500?\u1493?\u1501? \u1506?\u1493?\u1500?\u1501?\par"
        rb"\pard\ltrpar left to right\par}"
    )

    html = html_of(rtf.from_bytes(source))

    assert f'<p dir="rtl">{HE}</p>' in html
    assert '<p dir="rtl">left to right</p>' not in html
    assert "left to right" in html


def test_an_explicitly_left_aligned_rtl_paragraph_stays_left_aligned():
    source = rb"{\rtf1\ansi\pard\rtlpar\ql RTL TEXT\par}"

    html = html_of(rtf.from_bytes(source))

    assert '<p dir="rtl" style="text-align: left">RTL TEXT</p>' in html


def test_right_alignment_is_implicit_for_an_rtl_paragraph():
    source = rb"{\rtf1\ansi\pard\rtlpar\qr RTL TEXT\par}"

    html = html_of(rtf.from_bytes(source))

    assert '<p dir="rtl">RTL TEXT</p>' in html


def test_an_rtf_round_trip_keeps_the_direction(tmp_path):
    path = tmp_path / "round.rtf"
    book_with(f'<p dir="rtl">{HE}</p>').write(path)

    html = html_of(rtf.read(path))

    assert f'<p dir="rtl">{HE}</p>' in html
