"""Multi-format extraction (PDF text/OCR, DOCX, PPTX, TXT); independent of Django and HTTP."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from hashlib import sha256
from importlib.metadata import version
from pathlib import Path
from pypdf import PdfReader

from .converters import convert_office_to_pdf, ocr_pdf_pages, render_txt_to_pdf

MAX_BYTES = 20 * 1024 * 1024
MAX_PAGES = 100


class ExtractionError(Exception):
    def __init__(self, code: str, message: str):
        self.code = code
        super().__init__(message)


@dataclass(frozen=True)
class ExtractedPage:
    page_number: int
    text: str
    status: str
    warnings: tuple[str, ...] = ()


@dataclass(frozen=True)
class ExtractionResult:
    page_count: int
    pages: tuple[ExtractedPage, ...]
    parser_version: str
    checksum_sha256: str
    ocr_enabled: bool = False

    def to_dict(self):
        return asdict(self)


_converter = None


def _get_converter():
    global _converter
    if _converter is None:
        try:
            from docling.document_converter import DocumentConverter, PdfFormatOption
            from docling.datamodel.base_models import InputFormat
            from docling.datamodel.pipeline_options import PdfPipelineOptions

            options = PdfPipelineOptions(do_ocr=False, do_table_structure=False)
            _converter = DocumentConverter(
                allowed_formats=[InputFormat.PDF],
                format_options={InputFormat.PDF: PdfFormatOption(pipeline_options=options)},
            )
        except ImportError as exc:
            raise ExtractionError("DEPENDENCY_MISSING", "Install backend/requirements.txt.") from exc
    return _converter


def _collect_docling_pages(path: Path, count: int) -> dict[int, list[str]]:
    conversion = _get_converter().convert(path, raises_on_error=True)
    from docling.datamodel.base_models import ConversionStatus

    if conversion.status != ConversionStatus.SUCCESS:
        raise ExtractionError("INCOMPLETE_CONVERSION", "Docling did not complete every page.")
    doc = conversion.document
    if len(doc.pages) != count:
        raise ExtractionError("PAGE_MAPPING_ERROR", "Converted page count does not match the PDF.")
    collected: dict[int, list[str]] = {i: [] for i in range(1, count + 1)}
    from docling_core.types.doc import ContentLayer

    for item, _level in doc.iterate_items(included_content_layers={ContentLayer.BODY, ContentLayer.FURNITURE}):
        text = getattr(item, "text", None)
        if text is None and hasattr(item, "export_to_markdown"):
            text = item.export_to_markdown(doc=doc)
        if not text or not text.strip():
            continue
        provs = getattr(item, "prov", [])
        if not provs:
            raise ExtractionError("PAGE_MAPPING_ERROR", "Text item has no source page provenance.")
        numbers = {prov.page_no for prov in provs}
        if any(number not in collected for number in numbers):
            raise ExtractionError("PAGE_MAPPING_ERROR", "Text provenance references an invalid page.")
        if len(numbers) == 1:
            collected[numbers.pop()].append(text.strip())
        else:
            # TextItem provenance carries the source character interval for each page.
            # Do not copy a merged paragraph or a whole multi-page table to every page.
            previous_end = 0
            for prov in sorted(provs, key=lambda p: p.charspan[0]):
                start, end = prov.charspan
                if not (previous_end <= start < end <= len(text)) or text[previous_end:start].strip():
                    raise ExtractionError("PAGE_MAPPING_ERROR", "Multi-page provenance has missing/overlapping character spans.")
                segment = text[start:end].strip()
                if segment:
                    collected[prov.page_no].append(segment)
                previous_end = end
            if text[previous_end:].strip():
                raise ExtractionError("PAGE_MAPPING_ERROR", "Multi-page provenance leaves unmapped source text.")
    return collected


def extract_pdf(
    path: Path,
    *,
    max_pages: int = MAX_PAGES,
    max_bytes: int = MAX_BYTES,
    ocr_enabled: bool = False,
    ocr_lang: str = "vie+eng",
    ocr_dpi: int = 220,
    ocr_min_chars: int = 10,
) -> ExtractionResult:
    path = Path(path)
    if not path.is_file():
        raise ExtractionError("FILE_NOT_FOUND", "PDF file does not exist.")
    if path.stat().st_size > max_bytes:
        raise ExtractionError("SIZE_LIMIT", "PDF exceeds the configured upload size.")
    original_digest = sha256(path.read_bytes()).hexdigest()
    try:
        with path.open("rb") as stream:
            if not stream.read(1024).lstrip().startswith(b"%PDF-"):
                raise ValueError("Not a PDF header")
        reader = PdfReader(path)
        if reader.is_encrypted:
            raise ExtractionError("ENCRYPTED_PDF", "Encrypted PDFs are not accepted.")
        count = len(reader.pages)
        if not count:
            raise ValueError("No pages")
        if count > max_pages:
            raise ExtractionError("PAGE_LIMIT", "PDF exceeds the configured page count.")
        raw_texts = [page.extract_text() or "" for page in reader.pages]
        images = [bool(page.images) for page in reader.pages]
        scanned_pages = [i for i, (text, has_image) in enumerate(zip(raw_texts, images), start=1) if not text.strip() and has_image]
        if scanned_pages and not ocr_enabled:
            raise ExtractionError(
                "OCR_REQUIRED",
                f"Page {scanned_pages[0]} is image-only; provide a text PDF or enable OCR.",
            )
        if not any(text.strip() for text in raw_texts) and not scanned_pages:
            raise ExtractionError("TEXT_LAYER_REQUIRED", "No usable text layer; this is not a successful extraction.")
    except ExtractionError:
        raise
    except Exception as exc:
        raise ExtractionError("INVALID_PDF", "PDF is corrupt or cannot be read.") from exc

    used_ocr = bool(scanned_pages and ocr_enabled)
    has_text_pages = any(text.strip() for text in raw_texts)
    try:
        collected: dict[int, list[str]] = {i: [] for i in range(1, count + 1)}
        if has_text_pages:
            collected = _collect_docling_pages(path, count)
        ocr_results: dict[int, tuple[str, tuple[str, ...]]] = {}
        if used_ocr:
            ocr_results = ocr_pdf_pages(
                path,
                scanned_pages,
                lang=ocr_lang,
                dpi=ocr_dpi,
                min_chars=ocr_min_chars,
            )

        pages = []
        total_ocr_chars = 0
        for number in range(1, count + 1):
            if number in ocr_results:
                text, warnings = ocr_results[number]
                total_ocr_chars += len("".join(text.split()))
                pages.append(ExtractedPage(number, text, "OK" if text.strip() else "BLANK", warnings))
            else:
                text = "\n".join(collected[number])
                if raw_texts[number - 1].strip() and not text.strip():
                    raise ExtractionError("INCOMPLETE_CONVERSION", f"Page {number} had text but conversion lost it.")
                warnings = ("IMAGE_CONTENT_NOT_TRANSCRIBED",) if images[number - 1] else ()
                pages.append(ExtractedPage(number, text, "OK" if text.strip() else "BLANK", warnings))

        if used_ocr and not has_text_pages and total_ocr_chars < ocr_min_chars:
            raise ExtractionError("OCR_LOW_QUALITY", "OCR did not recover sufficient readable text from scanned PDF.")
        if not any(page.text.strip() for page in pages):
            raise ExtractionError("TEXT_LAYER_REQUIRED", "Extraction produced no readable text.")
        if sha256(path.read_bytes()).hexdigest() != original_digest:
            raise ExtractionError("SOURCE_CHANGED", "Source changed during conversion; discard the result and retry a fixed version.")

        parser_label = f"tesseract+{version('docling')}" if (used_ocr and has_text_pages) else (
            "tesseract-ocr" if used_ocr else version("docling")
        )
        return ExtractionResult(count, tuple(pages), parser_label, original_digest, ocr_enabled=used_ocr)
    except ExtractionError:
        raise
    except Exception as exc:
        raise ExtractionError("CONVERSION_FAILED", "Document conversion failed; check local diagnostic logs and dependencies.") from exc


def extract_document(
    path: Path,
    *,
    file_type: str = "PDF",
    canonical_pdf_out: Path | None = None,
    max_pages: int = MAX_PAGES,
    max_bytes: int = MAX_BYTES,
    ocr_enabled: bool = True,
    ocr_lang: str = "vie+eng",
    ocr_dpi: int = 220,
    ocr_min_chars: int = 10,
) -> ExtractionResult:
    path = Path(path)
    kind = (file_type or "PDF").upper()
    if kind == "PDF":
        return extract_pdf(
            path,
            max_pages=max_pages,
            max_bytes=max_bytes,
            ocr_enabled=ocr_enabled,
            ocr_lang=ocr_lang,
            ocr_dpi=ocr_dpi,
            ocr_min_chars=ocr_min_chars,
        )
    if not path.is_file():
        raise ExtractionError("FILE_NOT_FOUND", "Document file does not exist.")
    if path.stat().st_size > max_bytes:
        raise ExtractionError("SIZE_LIMIT", "Document exceeds the configured upload size.")
    if canonical_pdf_out is None:
        raise ExtractionError("CONVERSION_FAILED", "Canonical PDF output path is required for non-PDF documents.")
    original_digest = sha256(path.read_bytes()).hexdigest()

    if kind == "TXT":
        rendered_pages = render_txt_to_pdf(path, canonical_pdf_out, max_pages=max_pages)
        pages = tuple(
            ExtractedPage(page_no, text, "OK" if text.strip() else "BLANK", ())
            for page_no, text in rendered_pages
        )
        if sha256(path.read_bytes()).hexdigest() != original_digest:
            raise ExtractionError("SOURCE_CHANGED", "Source changed during conversion.")
        return ExtractionResult(len(pages), pages, f"reportlab-{version('reportlab')}", original_digest, ocr_enabled=False)

    if kind in {"DOCX", "PPTX"}:
        convert_office_to_pdf(path, canonical_pdf_out, max_pages=max_pages)
        pdf_result = extract_pdf(
            canonical_pdf_out,
            max_pages=max_pages,
            max_bytes=max(max_bytes * 4, 80 * 1024 * 1024),
            ocr_enabled=ocr_enabled,
            ocr_lang=ocr_lang,
            ocr_dpi=ocr_dpi,
            ocr_min_chars=ocr_min_chars,
        )
        if sha256(path.read_bytes()).hexdigest() != original_digest:
            raise ExtractionError("SOURCE_CHANGED", "Source changed during conversion.")
        return ExtractionResult(
            pdf_result.page_count,
            pdf_result.pages,
            f"libreoffice+{pdf_result.parser_version}",
            original_digest,
            ocr_enabled=pdf_result.ocr_enabled,
        )

    raise ExtractionError("UNSUPPORTED_FORMAT", f"Unsupported document type: {kind}")
