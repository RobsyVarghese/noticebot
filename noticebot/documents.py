"""Text extraction: PDF text layer first, Tesseract OCR for scanned pages."""
import io
import re

MIN_CHARS_PER_PAGE = 40   # below this a page is treated as scanned


def normalise(text):
    return re.sub(r"[ \t]+", " ", re.sub(r"\n{3,}", "\n\n", text or "")).strip()


def ocr_image(img, lang="eng+mal"):
    import pytesseract
    return pytesseract.image_to_string(img, lang=lang)


def extract_pdf_text(data: bytes, ocr=ocr_image):
    """Return text from PDF bytes. Pages with no usable text layer go through OCR."""
    import pdfplumber
    parts = []
    with pdfplumber.open(io.BytesIO(data)) as pdf:
        for page in pdf.pages:
            text = page.extract_text() or ""
            if len(text.strip()) < MIN_CHARS_PER_PAGE:
                try:
                    text = ocr(page.to_image(resolution=200).original) or text
                except Exception:
                    pass  # keep whatever text layer there was
            parts.append(text)
    return normalise("\n\n".join(parts))
