import io
import shutil

import pytest
from PIL import Image, ImageDraw, ImageFont

from noticebot import documents


def scanned_pdf(text):
    img = Image.new("RGB", (1200, 300), "white")
    ImageDraw.Draw(img).text((40, 100), text, fill="black", font=ImageFont.load_default(size=48))
    buf = io.BytesIO()
    img.save(buf, "PDF", resolution=150)
    return buf.getvalue()


@pytest.mark.skipif(not shutil.which("tesseract"), reason="tesseract not installed")
def test_scanned_pdf_falls_back_to_ocr():
    data = scanned_pdf("Last date for exam fee is 10 January")
    assert "exam fee" in documents.extract_pdf_text(data).lower()


def test_ocr_not_used_when_text_layer_exists(monkeypatch):
    calls = []
    monkeypatch.setattr(documents, "MIN_CHARS_PER_PAGE", 0)
    documents.extract_pdf_text(scanned_pdf("hello"), ocr=lambda im: calls.append(1) or "")
    assert calls == []