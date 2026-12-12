"""RTF lists, in both directions (issue #16)."""

import re

import pytest

import bookport
from bookport import Book, Metadata

BS = chr(92)


def word_list(*items, marker=BS + "'b7"):
    body = "".join(
        BS + "pard" + BS + "ls1" + BS + "ilvl0{" + BS + "listtext " + marker + BS + "tab}" + text + BS + "par"
        for text in items
    )
    return ("{" + BS + "rtf1" + BS + "ansi{" + BS + "fonttbl{" + BS + "f0 Arial;}}" + body + "}").encode("latin-1")


def book_with(html_body):
    book = Book(Metadata(title="T", authors=["A"]))
    book.add(
        "c.xhtml",
        '<?xml version="1.0"?><html xmlns="http://www.w3.org/1999/xhtml"><head><title>t</title></head>'
        f"<body>{html_body}</body></html>",
        spine=True,
    )
    return book


def html_of(path):
    return "".join(resource.data.decode("utf-8") for _, resource in bookport.read(path).documents())


def test_a_word_style_bullet_list_is_a_list(tmp_path):
    (tmp_path / "in.rtf").write_bytes(word_list("ALPHA", "BETA"))
    html = html_of(tmp_path / "in.rtf")
    assert "<ul><li>ALPHA</li><li>BETA</li></ul>" in html
    assert BS not in html  # the listtext group is not part of the text


def test_a_word_style_numbered_list_is_ordered(tmp_path):
    (tmp_path / "in.rtf").write_bytes(word_list("ONE", "TWO", marker="1."))
    assert "<ol><li>ONE</li><li>TWO</li></ol>" in html_of(tmp_path / "in.rtf")


def test_a_deeper_level_nests_inside_the_item_above(tmp_path):
    body = (BS + "pard" + BS + "ls1" + BS + "ilvl0{" + BS + "listtext " + BS + "'b7" + BS + "tab}OUTER" + BS + "par"
            + BS + "pard" + BS + "ls1" + BS + "ilvl1{" + BS + "listtext" + BS + "'b7" + BS + "tab}INNER" + BS + "par")
    (tmp_path / "in.rtf").write_bytes(("{" + BS + "rtf1" + BS + "ansi" + body + "}").encode("latin-1"))
    html = html_of(tmp_path / "in.rtf")
    assert "<ul><li>OUTER<ul><li>INNER</li></ul></li></ul>" in html


def test_an_epub_becomes_rtf_lists_and_comes_back_with_four_items(tmp_path):
    book_with("<ul><li>ALPHA</li><li>BETA</li></ul><ol><li>ONE</li><li>TWO</li></ol>").write(tmp_path / "o.rtf")
    raw = (tmp_path / "o.rtf").read_text(encoding="latin-1")
    assert "listtable" in raw
    assert BS + "ls" in raw
    assert BS + "listtext" in raw
    html = html_of(tmp_path / "o.rtf")
    assert html.count("<li") == 4
    assert "<ul><li>ALPHA</li><li>BETA</li></ul>" in html
    assert "<ol><li>ONE</li><li>TWO</li></ol>" in html


def test_a_paragraph_between_lists_is_not_a_list_item(tmp_path):
    book_with("<ul><li>ALPHA</li></ul><p>BETWEEN</p><ul><li>BETA</li></ul>").write(tmp_path / "o.rtf")
    html = html_of(tmp_path / "o.rtf")
    assert html.count("<ul>") == 2
    assert "<p>BETWEEN</p>" in html

    (tmp_path / "in.rtf").write_bytes(word_list("ALPHA"))
    plain = ("{" + BS + "rtf1" + BS + "ansi" + BS + "pard" + BS + "fs24 PLAIN" + BS + "par}")
    (tmp_path / "plain.rtf").write_bytes(plain.encode("latin-1"))
    assert "<p>PLAIN</p>" in html_of(tmp_path / "plain.rtf")


# ---- review of #24: one test per case ---------------------------------------------------------------



def body_of(path):
    return re.search(r"<body[^>]*>(.*)</body>", html_of(path), re.DOTALL).group(1)


def written(tmp_path, html):
    book_with(html).write(tmp_path / "o.rtf")
    return (tmp_path / "o.rtf").read_text(encoding="latin-1")


def rtf(text):
    return ("{" + BS + "rtf1" + BS + "ansi{" + BS + "fonttbl{" + BS + "f0 Arial;}}" + text + "}").encode("latin-1")


# 1. numbered lists show their numbers

def test_a_numbered_level_names_its_own_number(tmp_path):
    raw = written(tmp_path, "<ol><li>ONE</li><li>TWO</li></ol>")
    # \'00 is the placeholder for level 1, and \levelnumbers says where it is
    assert "{" + BS + "leveltext" + BS + "'02" + BS + "'00.;}{" + BS + "levelnumbers" + BS + "'01;}" in raw
    assert "{" + BS + "levelnumbers;}" not in raw  # an empty \levelnumbers left the number out


# 2. the right numbers

def test_ol_start_is_written_as_the_first_number(tmp_path):
    raw = written(tmp_path, '<ol start="5"><li>five</li><li>six</li></ol>')
    assert BS + "levelstartat5" in raw and BS + "levelstartat1" not in raw
    assert '<ol start="5"><li>five</li><li>six</li></ol>' in body_of(tmp_path / "o.rtf")


def test_a_nested_bullet_list_is_bullets_at_its_level(tmp_path):
    raw = written(tmp_path, "<ol><li>one<ul><li>sub</li></ul></li><li>two</li></ol>")
    lists = re.findall(r"\{\\list\\listtemplateid(\d+)(.*?)\\listid\1\}", raw)
    assert len(lists) == 2 and all(levels.count("listlevel") == 9 for _, levels in lists)
    assert "levelnfc23" in lists[1][1] and "levelnfc0" not in lists[1][1]  # every level of the inner list is a bullet
    assert BS + "ls2" + BS + "ilvl1" in raw
    assert "<ol><li>one<ul><li>sub</li></ul></li><li>two</li></ol>" in body_of(tmp_path / "o.rtf")


def test_an_item_of_paragraphs_is_still_an_item(tmp_path):
    raw = written(tmp_path, "<ol><li><p>one a</p><p>one b</p></li><li>two</li></ol>")
    assert raw.count(BS + "ls1" + BS + "ilvl0") == 2  # "one a" carries the marker, so it is item 1 and "two" item 2
    assert "<ol><li>one a<p>one b</p></li><li>two</li></ol>" in body_of(tmp_path / "o.rtf")


# 3. reading back keeps the numbering

@pytest.mark.parametrize(
    "html",
    [
        '<ol start="999"><li>x</li><li>y</li><li>z</li></ol>',
        '<ol type="i"><li>x</li><li>y</li></ol>',
        '<ol type="A" start="3"><li>x</li></ol>',
    ],
)
def test_type_and_start_round_trip(tmp_path, html):
    written(tmp_path, html)
    assert html in body_of(tmp_path / "o.rtf")


@pytest.mark.parametrize(
    "markers, opening",
    [(["5.", "6."], '<ol start="5">'), (["z.", "aa.", "ab."], '<ol type="a" start="26">'),
     (["999.", "1000.", "1001."], '<ol start="999">'), (["iv.", "v."], '<ol type="i" start="4">')],
)
def test_markers_of_a_list_with_no_definition_are_read_as_numbers(tmp_path, markers, opening):
    items = "".join(BS + "pard" + BS + "ls1{" + BS + "listtext " + m + BS + "tab}item" + BS + "par" for m in markers)
    (tmp_path / "in.rtf").write_bytes(rtf(items))
    html = body_of(tmp_path / "in.rtf")
    assert html.startswith(opening) and html.count("<li>") == len(markers) and html.count("<ol") == 1


def test_a_table_inside_an_item_keeps_the_list_whole(tmp_path):
    written(tmp_path, "<ol><li>one<table><tr><td>cell</td></tr></table></li><li>two</li></ol><p>after</p>")
    html = body_of(tmp_path / "o.rtf")
    assert "<ol><li>one<table><tr><td>cell</td></tr></table></li><li>two</li></ol><p>after</p>" in html


def test_a_table_after_a_list_still_ends_it(tmp_path):
    written(tmp_path, "<ol><li>one</li></ol><table><tr><td>cell</td></tr></table><ol><li>again</li></ol>")
    html = body_of(tmp_path / "o.rtf")
    assert "<ol><li>one</li></ol><table>" in html and html.count("<ol") == 2


# 4. Word's order: the marker group before the paragraph's own \pard, and \pard inside the group

def test_word_writes_listtext_before_the_pard(tmp_path):
    item = "{" + BS + "listtext" + BS + "pard" + BS + "plain %s" + BS + "tab}" + BS + "pard" + BS + "plain " + BS + "ls1" + BS + "ilvl0 {%s" + BS + "par}"
    (tmp_path / "in.rtf").write_bytes(rtf(item % ("1.", "One") + item % ("2.", "Two")))
    assert "<ol><li>One</li><li>Two</li></ol>" in body_of(tmp_path / "in.rtf")


def test_a_pard_inside_listtext_keeps_the_paragraphs_ls(tmp_path):
    item = BS + "pard" + BS + "plain " + BS + "ls1" + BS + "ilvl0{" + BS + "listtext" + BS + "pard" + BS + "plain %s" + BS + "tab}%s" + BS + "par"
    (tmp_path / "in.rtf").write_bytes(rtf(item % ("1.", "One") + item % ("2.", "Two")))
    assert "<ol><li>One</li><li>Two</li></ol>" in body_of(tmp_path / "in.rtf")


def test_a_marker_with_no_list_stays_text(tmp_path):
    (tmp_path / "in.rtf").write_bytes(rtf(BS + "pard{" + BS + "listtext 1." + BS + "tab}One" + BS + "par"))
    assert "<p>1. One</p>" in body_of(tmp_path / "in.rtf")


def test_a_list_definition_decides_bullet_or_number_over_the_marker(tmp_path):
    table = ("{" + BS + "*" + BS + "listtable{" + BS + "list" + BS + "listtemplateid1{" + BS + "listlevel" + BS
             + "levelnfc23" + BS + "levelstartat1}" + BS + "listid7}}{" + BS + "*" + BS + "listoverridetable{" + BS
             + "listoverride" + BS + "listid7" + BS + "listoverridecount0" + BS + "ls1}}")
    item = BS + "pard" + BS + "ls1{" + BS + "listtext 1." + BS + "tab}One" + BS + "par"
    (tmp_path / "in.rtf").write_bytes(rtf(table + item))
    assert "<ul><li>One</li></ul>" in body_of(tmp_path / "in.rtf")


# 5. a list inside a table cell keeps its markers

def test_a_list_in_a_table_cell_keeps_its_markers_as_text(tmp_path):
    row = (BS + "trowd" + BS + "cellx2000" + BS + "cellx4000" + BS + "pard" + BS + "intbl" + BS + "ls1{" + BS
           + "listtext" + BS + "'95" + BS + "tab}in cell" + BS + "cell" + BS + "pard" + BS + "intbl" + BS + "ls2{" + BS
           + "listtext 1." + BS + "tab}First" + BS + "par" + BS + "pard" + BS + "intbl" + BS + "ls2{" + BS
           + "listtext 2." + BS + "tab}Second" + BS + "cell" + BS + "row" + BS + "pard x" + BS + "par")
    (tmp_path / "in.rtf").write_bytes(rtf(row))
    html = body_of(tmp_path / "in.rtf")
    assert "<td>• in cell</td>" in html and "<td>1. First<br/>2. Second</td>" in html


# ---- second review of #24 ---------------------------------------------------------------------------------

HEADINGS = "{" + BS + "stylesheet{" + BS + "s1 heading 1;}}"


def test_word_numbered_headings_keep_their_numbers(tmp_path):
    item = BS + "pard" + BS + "s1" + BS + "outlinelevel0" + BS + "ls1" + BS + "ilvl0{" + BS + "listtext %s" + BS + "tab}%s" + BS + "par"
    (tmp_path / "in.rtf").write_bytes(rtf(HEADINGS + item % ("1.", "Introduction") + BS + "pard Body text." + BS + "par"
                                          + item % ("2.", "Method")))
    html = body_of(tmp_path / "in.rtf")
    assert re.search(r"<h1[^>]*>1\. Introduction</h1>", html) and re.search(r"<h1[^>]*>2\. Method</h1>", html)
    assert "<ol" not in html


def test_an_item_of_a_heading_numbering_list_is_not_a_list(tmp_path):
    heading = BS + "pard" + BS + "s1" + BS + "outlinelevel0" + BS + "ls1" + BS + "ilvl0{" + BS + "listtext 1." + BS + "tab}Intro" + BS + "par"
    item = BS + "pard" + BS + "ls1" + BS + "ilvl1{" + BS + "listtext 1.1" + BS + "tab}item" + BS + "par"
    (tmp_path / "in.rtf").write_bytes(rtf(HEADINGS + heading + item))
    html = body_of(tmp_path / "in.rtf")
    assert "<p>1.1 item</p>" in html and "<ol" not in html


def test_blank_lines_after_an_item_read_in_linear_time(tmp_path):
    import time

    def seconds(n):
        (tmp_path / "in.rtf").write_bytes(rtf(BS + "pard" + BS + "ls1" + BS + "ilvl0{" + BS + "listtext 1." + BS + "tab}a"
                                              + BS + "par" + (BS + "pard" + BS + "par") * n))
        start = time.perf_counter()
        html_of(tmp_path / "in.rtf")
        return time.perf_counter() - start

    small, large = seconds(2000), seconds(16000)
    assert large < max(small, 0.02) * 20  # 8 times the lines: quadratic would be about 64 times the time


@pytest.mark.parametrize(
    "html, markers",
    [
        ('<ol><li>a</li><li value="7">b</li><li>c</li></ol>', ["1.", "7.", "8."]),
        ('<ol start="-2"><li>a</li><li>b</li></ol>', ["-2.", "-1."]),
        ('<ol type="a" start="26"><li>z</li><li>aa</li><li>ab</li></ol>', ["z.", "aa.", "ab."]),
    ],
)
def test_numbering_rtf_cannot_show_stays_text(tmp_path, html, markers):
    raw = written(tmp_path, html)
    assert BS + "listtable" not in raw
    text = body_of(tmp_path / "o.rtf")
    for marker in markers:
        assert f">{marker}\t" in text


def test_letters_up_to_z_are_still_a_list(tmp_path):
    raw = written(tmp_path, '<ol type="a" start="25"><li>y</li><li>z</li></ol>')
    assert BS + "listtable" in raw
    assert '<ol type="a" start="25"><li>y</li><li>z</li></ol>' in body_of(tmp_path / "o.rtf")


def test_a_tenth_level_is_text_not_a_sibling_of_the_ninth(tmp_path):
    deep = "".join(f"<ul><li>L{k}" for k in range(1, 11)) + "</li></ul>" * 10
    raw = written(tmp_path, deep)
    assert BS + "ilvl9" not in raw
    html = body_of(tmp_path / "o.rtf")
    assert "<li>L9</li>" in html and "<li>L10" not in html and "•\tL10" in html


def test_a_right_to_left_list_keeps_its_direction(tmp_path):
    written(tmp_path, '<ul dir="rtl"><li>א</li><li>ב</li></ul>')
    assert '<ul><li dir="rtl">א</li><li dir="rtl">ב</li></ul>' in body_of(tmp_path / "o.rtf")
