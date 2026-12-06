"""Format converters (TXT/DOCX/PPTX -> Canonical PDF) and selective Tesseract OCR."""
from __future__ import annotations

import shutil
import subprocess
import tempfile
import unicodedata
from pathlib import Path

from pypdf import PdfReader
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas

FONT_CANDIDATES = (
    "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
    "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
    "/usr/share/fonts/truetype/noto/NotoSans-Regular.ttf",
    "C:/Windows/Fonts/arial.ttf",
    "C:/Windows/Fonts/segoeui.ttf",
    "C:/Windows/Fonts/tahoma.ttf",
)

_UNICODE_FONT_NAME = None


def _ensure_unicode_font() -> str:
    global _UNICODE_FONT_NAME
    if _UNICODE_FONT_NAME is not None:
        return _UNICODE_FONT_NAME
    for candidate in FONT_CANDIDATES:
        path = Path(candidate)
        if path.is_file():
            font_name = "OhayoUnicodeSans"
            if font_name not in pdfmetrics.getRegisteredFontNames():
                pdfmetrics.registerFont(TTFont(font_name, str(path)))
            _UNICODE_FONT_NAME = font_name
            return font_name
    _UNICODE_FONT_NAME = "Helvetica"
    return _UNICODE_FONT_NAME


def _wrap_paragraph(text: str, font_name: str, font_size: float, max_width: float) -> list[str]:
    if not text:
        return [""]
    lines: list[str] = []
    current = ""
    for word in text.split(" "):
        candidate = f"{current} {word}" if current else word
        if pdfmetrics.stringWidth(candidate, font_name, font_size) <= max_width:
            current = candidate
            continue
        if current:
            lines.append(current)
            current = ""
        if pdfmetrics.stringWidth(word, font_name, font_size) <= max_width:
            current = word
            continue
        # Break unusually long tokens without spaces cleanly by character width.
        chunk = ""
        for ch in word:
            if pdfmetrics.stringWidth(chunk + ch, font_name, font_size) <= max_width:
                chunk += ch
            else:
                if chunk:
                    lines.append(chunk)
                chunk = ch
        current = chunk
    if current:
        lines.append(current)
    return lines or [""]


def render_txt_to_pdf(source_path: Path, dest_pdf_path: Path, *, max_pages: int = 100) -> list[tuple[int, str]]:
    """Render a UTF-8 TXT file into a clean Unicode A4 PDF and return (page_number, text) pairs."""
    from .parser import ExtractionError

    raw = Path(source_path).read_bytes()
    if b"\x00" in raw:
        raise ExtractionError("UNSUPPORTED_FORMAT", "Binary file is not a valid TXT document.")
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ExtractionError("INVALID_DOCUMENT", "TXT file must be valid UTF-8 text.") from exc
    normalized = unicodedata.normalize("NFC", text.replace("\r\n", "\n").replace("\r", "\n"))
    if not normalized.strip():
        raise ExtractionError("TEXT_LAYER_REQUIRED", "TXT file contains no readable text.")

    font_name = _ensure_unicode_font()
    font_size = 10.5
    line_height = 15.0
    width, height = A4
    margin_x = 48.0
    margin_top = 52.0
    margin_bottom = 52.0
    max_width = width - 2 * margin_x
    lines_per_page = max(1, int((height - margin_top - margin_bottom) // line_height))

    wrapped_lines: list[str] = []
    for paragraph in normalized.split("\n"):
        wrapped_lines.extend(_wrap_paragraph(paragraph, font_name, font_size, max_width))

    pages_lines: list[list[str]] = [
        wrapped_lines[idx: idx + lines_per_page]
        for idx in range(0, len(wrapped_lines), lines_per_page)
    ]
    if not pages_lines:
        raise ExtractionError("TEXT_LAYER_REQUIRED", "TXT file contains no readable pages.")
    if len(pages_lines) > max_pages:
        raise ExtractionError("PAGE_LIMIT", f"TXT document exceeds {max_pages} rendered pages.")

    dest_pdf_path = Path(dest_pdf_path)
    dest_pdf_path.parent.mkdir(parents=True, exist_ok=True)
    canvas = Canvas(str(dest_pdf_path), pagesize=A4)
    result_pages: list[tuple[int, str]] = []
    for page_no, page_lines in enumerate(pages_lines, start=1):
        canvas.setFont(font_name, font_size)
        y = height - margin_top
        for line in page_lines:
            if line:
                canvas.drawString(margin_x, y, line)
            y -= line_height
        canvas.showPage()
        result_pages.append((page_no, "\n".join(page_lines).strip()))
    canvas.save()
    return result_pages


def convert_office_to_pdf(source_path: Path, dest_pdf_path: Path, *, max_pages: int = 100, timeout: int = 180) -> int:
    """Convert DOCX or PPTX to canonical PDF using LibreOffice headless in an isolated profile."""
    from .parser import ExtractionError

    soffice = shutil.which("soffice") or shutil.which("libreoffice")
    if not soffice:
        raise ExtractionError("CONVERTER_UNAVAILABLE", "LibreOffice headless converter is not installed.")

    source_path = Path(source_path).resolve()
    dest_pdf_path = Path(dest_pdf_path)
    dest_pdf_path.parent.mkdir(parents=True, exist_ok=True)

    with tempfile.TemporaryDirectory() as tmp:
        tmp_path = Path(tmp)
        profile_dir = tmp_path / "lo-profile"
        out_dir = tmp_path / "out"
        profile_dir.mkdir()
        out_dir.mkdir()
        command = [
            soffice,
            "--headless",
            "--nologo",
            "--nofirststartwizard",
            "--nodefault",
            "--norestore",
            f"-env:UserInstallation={profile_dir.as_uri()}",
            "--convert-to",
            "pdf",
            "--outdir",
            str(out_dir),
            str(source_path),
        ]
        try:
            completed = subprocess.run(
                command,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
                timeout=timeout,
                check=False,
            )
        except subprocess.TimeoutExpired as exc:
            raise ExtractionError("TIMEOUT", "Office document conversion timed out.") from exc

        generated = out_dir / f"{source_path.stem}.pdf"
        if completed.returncode != 0 or not generated.is_file():
            pdfs = list(out_dir.glob("*.pdf"))
            if not pdfs:
                raise ExtractionError("CONVERSION_FAILED", "Office document could not be converted to PDF.")
            generated = pdfs[0]

        shutil.copyfile(generated, dest_pdf_path)

    try:
        reader = PdfReader(dest_pdf_path)
        count = len(reader.pages)
    except Exception as exc:
        dest_pdf_path.unlink(missing_ok=True)
        raise ExtractionError("CONVERSION_FAILED", "Converted PDF is unreadable.") from exc

    if count < 1:
        dest_pdf_path.unlink(missing_ok=True)
        raise ExtractionError("CONVERSION_FAILED", "Converted PDF has no pages.")
    if count > max_pages:
        dest_pdf_path.unlink(missing_ok=True)
        raise ExtractionError("PAGE_LIMIT", f"Converted document exceeds {max_pages} pages.")
    return count


def ocr_pdf_pages(
    pdf_path: Path,
    page_numbers: list[int],
    *,
    lang: str = "vie+eng",
    dpi: int = 220,
    min_chars: int = 10,
    timeout: int = 300,
) -> dict[int, tuple[str, tuple[str, ...]]]:
    """Run selective Tesseract OCR only on specified scanned PDF pages."""
    from .parser import ExtractionError

    pdftoppm = shutil.which("pdftoppm")
    tesseract = shutil.which("tesseract")
    if not pdftoppm or not tesseract:
        raise ExtractionError("OCR_UNAVAILABLE", "Tesseract OCR or poppler-utils is not installed.")

    pdf_path = Path(pdf_path)
    results: dict[int, tuple[str, tuple[str, ...]]] = {}
    per_page_timeout = max(15, int(timeout / max(1, len(page_numbers))))

    with tempfile.TemporaryDirectory() as tmp:
        tmp_dir = Path(tmp)
        for page_no in page_numbers:
            prefix = tmp_dir / f"page_{page_no}"
            try:
                render = subprocess.run(
                    [pdftoppm, "-png", "-gray", "-r", str(dpi), "-f", str(page_no), "-l", str(page_no), str(pdf_path), str(prefix)],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    timeout=per_page_timeout,
                    check=False,
                )
            except subprocess.TimeoutExpired as exc:
                raise ExtractionError("TIMEOUT", f"OCR rendering timed out on page {page_no}.") from exc
            images = sorted(tmp_dir.glob(f"page_{page_no}*.png"))
            if render.returncode != 0 or not images:
                raise ExtractionError("CONVERSION_FAILED", f"Failed to render page {page_no} for OCR.")
            image_path = images[0]
            try:
                ocr = subprocess.run(
                    [tesseract, str(image_path), "stdout", "-l", lang, "--oem", "1", "--psm", "6"],
                    stdout=subprocess.PIPE,
                    stderr=subprocess.DEVNULL,
                    timeout=per_page_timeout,
                    check=False,
                )
            except subprocess.TimeoutExpired as exc:
                raise ExtractionError("TIMEOUT", f"OCR recognition timed out on page {page_no}.") from exc
            if ocr.returncode != 0:
                raise ExtractionError("OCR_FAILED", f"OCR failed on page {page_no}.")
            text = unicodedata.normalize("NFC", ocr.stdout.decode("utf-8", errors="replace").replace("\r\n", "\n")).strip()
            warnings = ("OCR_PAGE",) if len(text) >= min_chars else ("OCR_PAGE", "OCR_LOW_TEXT")
            results[page_no] = (text, warnings)
            image_path.unlink(missing_ok=True)

    return results
