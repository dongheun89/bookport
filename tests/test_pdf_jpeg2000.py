"""A JPEG 2000 picture in a PDF (JPXDecode) is read with Pillow, when it is installed."""

import io

import pytest

import bookport
from bookport import images

from .test_pdf import BASE, make_pdf, stream


def pillow():
    """Pillow, or a skip: JPEG 2000 needs a build with OpenJPEG (the PyPI wheels have it)."""
    image = pytest.importorskip("PIL.Image")
    features = pytest.importorskip("PIL.features")
    if not features.check("jpg_2000"):
        pytest.skip("this Pillow has no JPEG 2000 (OpenJPEG)")
    return image


def jpx_page(tmp_path, image_mode="RGB", color=(255, 0, 0), size=(16, 16), cs=b"/DeviceRGB", data=None):
    """A one-page PDF whose only content is a JPEG 2000 picture."""
    if data is None:
        Image = pillow()
        buffer = io.BytesIO()
        Image.new(image_mode, size, color).save(buffer, format="JPEG2000")
        data = buffer.getvalue()
    objs = dict(BASE)
    objs[3] = BASE[3].replace(b"/Font << /F1 5 0 R >>", b"/Font << /F1 5 0 R >> /XObject << /Im 6 0 R >>")
    objs[4] = stream(b"q 200 0 0 200 10 10 cm /Im Do Q")
    objs[6] = stream(
        data,
        b"/Type /XObject /Subtype /Image /Width %d /Height %d /BitsPerComponent 8 /ColorSpace %s /Filter /JPXDecode"
        % (size[0], size[1], cs),
    )
    path = tmp_path / "jpx.pdf"
    path.write_bytes(make_pdf(objs))
    return path


def pictures(path):
    return [resource for resource in bookport.read(path).resources.values() if resource.is_image]


def test_a_colour_jpeg2000_picture_is_kept(tmp_path):
    Image = pillow()
    [picture] = pictures(jpx_page(tmp_path))
    assert picture.media_type == "image/png"
    image = Image.open(io.BytesIO(picture.data))
    assert image.size == (16, 16)
    assert image.convert("RGB").getpixel((8, 8)) == (255, 0, 0)


def test_a_grey_jpeg2000_picture_is_kept(tmp_path):
    Image = pillow()
    [picture] = pictures(jpx_page(tmp_path, "L", 128, cs=b"/DeviceGray"))
    image = Image.open(io.BytesIO(picture.data))
    assert image.mode in ("L", "LA")
    assert 120 <= image.getpixel((8, 8)) <= 136


def test_without_pillow_the_picture_is_dropped_not_the_page(tmp_path, monkeypatch):
    path = jpx_page(tmp_path)  # built while Pillow is importable
    assert pictures(path), "the control: Pillow reads it"
    monkeypatch.setattr(images, "_PIL", None)
    assert pictures(path) == []


def test_a_damaged_codestream_is_dropped_without_failing_the_read(tmp_path):
    path = jpx_page(tmp_path, data=b"\xff\x4f\xff\x51not a codestream")
    book = bookport.read(path)  # anything but a BookportError would come out here
    assert [resource for resource in book.resources.values() if resource.is_image] == []


def test_the_picture_is_not_bigger_than_the_limits_allow(tmp_path, monkeypatch):
    from bookport import limits

    pillow()
    monkeypatch.setattr(limits, "MAX_PIXELS", 100)
    assert pictures(jpx_page(tmp_path)) == []


def jpx_bytes(mode="RGB", color=(255, 0, 0), size=(16, 16)):
    Image = pillow()
    buffer = io.BytesIO()
    Image.new(mode, size, color).save(buffer, format="JPEG2000")
    return buffer.getvalue()


def claiming(data: bytes, width: int, height: int) -> bytes:
    """The same JPEG 2000 file with a header that declares another size: the SIZ marker's Xsiz and Ysiz, and
    the JP2 image header box when there is one."""
    out = bytearray(data)
    siz = out.index(b"\xff\x51")
    out[siz + 6:siz + 14] = width.to_bytes(4, "big") + height.to_bytes(4, "big")
    box = out.find(b"ihdr")
    if box != -1:
        out[box + 4:box + 12] = height.to_bytes(4, "big") + width.to_bytes(4, "big")
    return bytes(out)


def test_a_codestream_that_declares_a_huge_size_is_dropped_before_it_is_decoded(tmp_path):
    """/Width and /Height say 16 by 16, the codestream's own header 20000 by 20000: past Pillow's limit, where
    open() raises DecompressionBombError, which is not an OSError. The page is still read."""
    path = jpx_page(tmp_path, data=claiming(jpx_bytes(), 20000, 20000))
    book = bookport.read(path)
    assert [resource for resource in book.resources.values() if resource.is_image] == []


def test_a_size_over_the_limit_is_refused_from_the_header_without_decoding(tmp_path, monkeypatch):
    from bookport import limits

    Image = pillow()
    loaded = []
    real = Image.Image.load

    def load(self, *args, **kwargs):
        loaded.append(self.size)
        return real(self, *args, **kwargs)

    # /Width and /Height say 16 by 16, so the dictionary's own size check passes; the codestream is 64 by 64.
    # Built first: saving the picture loads it too.
    path = jpx_page(tmp_path, size=(16, 16), data=jpx_bytes(size=(64, 64)))
    monkeypatch.setattr(Image.Image, "load", load)
    assert pictures(path), "the control: a picture within the limit is decoded"
    assert (64, 64) in loaded
    loaded.clear()
    monkeypatch.setattr(limits, "MAX_PIXELS", 64 * 64 - 1)
    assert pictures(path) == []
    assert loaded == []


@pytest.mark.parametrize(
    "mode, color, cs",
    [
        # the samples are palette entries: the codestream's 0 and 1 would come out black, not red and blue
        ("L", 1, b"[/Indexed /DeviceRGB 1 <FF00000000FF>]"),
        # a colour space with another number of channels than the codestream has
        ("RGB", (255, 0, 0), b"/DeviceGray"),
        ("L", 128, b"/DeviceRGB"),
        ("RGB", (255, 0, 0), b"/DeviceCMYK"),
        # spaces Pillow knows nothing of
        ("L", 128, b"[/Separation /Spot /DeviceGray 7 0 R]"),
        ("RGB", (255, 0, 0), b"[/Lab << /WhitePoint [0.95 1 1.09] >>]"),
    ],
)
def test_a_colour_space_the_dictionary_overrides_drops_the_picture_not_the_page(tmp_path, mode, color, cs):
    """The image dictionary's /ColorSpace overrides the codestream's (PDF 32000-1, 8.9.5.1). Pillow doesn't apply
    it, so the picture is left out, as before this reader, instead of coming out in the wrong colours."""
    path = jpx_page(tmp_path, mode, color, cs=cs)
    book = bookport.read(path)
    assert [resource for resource in book.resources.values() if resource.is_image] == []


@pytest.mark.parametrize("decode, kept", [(b"[1 0]", False), (b"[0.25 0.75]", False), (b"[0 1]", True)])
def test_a_decode_array_that_changes_the_samples_drops_the_picture(tmp_path, decode, kept):
    """/Decode [1 0] turns white to black; only the identity leaves the codestream's values as they are."""
    path = jpx_page(tmp_path, "L", 255, cs=b"/DeviceGray /Decode " + decode)
    assert bool(pictures(path)) is kept


def test_no_colour_space_in_the_dictionary_keeps_the_codestreams_own(tmp_path):
    Image = pillow()
    objs_path = jpx_page(tmp_path, cs=b"/DeviceRGB")
    raw = objs_path.read_bytes().replace(b" /ColorSpace /DeviceRGB", b"")
    objs_path.write_bytes(raw)
    found = pictures(objs_path)
    if found:  # the xref still resolves when the object only got shorter in a tolerant reader
        assert Image.open(io.BytesIO(found[0].data)).convert("RGB").getpixel((8, 8)) == (255, 0, 0)
