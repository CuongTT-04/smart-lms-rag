"""Private storage, outside public MEDIA_ROOT, with server-owned relative keys."""
import hashlib
import re
import uuid
import zipfile
from pathlib import Path
from defusedxml import ElementTree as SafeET
from django.conf import settings
from pypdf import PdfReader
from .exceptions import DocumentError

EXT_BY_TYPE = {
    "PDF": "pdf",
    "DOCX": "docx",
    "PPTX": "pptx",
    "TXT": "txt",
}
CONTENT_TYPES = {
    "PDF": "application/pdf",
    "DOCX": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    "PPTX": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    "TXT": "text/plain; charset=utf-8",
}
MAX_ZIP_UNCOMPRESSED_BYTES = 100 * 1024 * 1024
SLIDE_ENTRY_RE = re.compile(r"^ppt/slides/slide\d+\.xml$")


def private_root():
    root = Path(getattr(settings, "DOCUMENTS_STORAGE_ROOT", Path(settings.BASE_DIR) / ".private/documents")).resolve()
    media = Path(settings.MEDIA_ROOT).resolve()
    if root.is_relative_to(media):
        raise DocumentError("UNSAFE_STORAGE", "Private documents must be outside MEDIA_ROOT.", 503)
    root.mkdir(parents=True, exist_ok=True)
    return root


def private_path(key):
    root = private_root()
    path = (root / key).resolve()
    if path == root or not path.is_relative_to(root):
        raise DocumentError("INVALID_STORAGE_KEY", "Invalid private storage key.", 503)
    return path


def _validate_ooxml_zip(path, expected_type, max_pages):
    try:
        with zipfile.ZipFile(path, "r") as archive:
            total_uncompressed = 0
            names = set()
            for info in archive.infolist():
                if info.flag_bits & 0x1:
                    raise DocumentError("INVALID_DOCUMENT", "Encrypted office documents are not supported.", 400)
                if info.filename.startswith("/") or ".." in Path(info.filename).parts:
                    raise DocumentError("INVALID_DOCUMENT", "Archive contains unsafe paths.", 400)
                total_uncompressed += info.file_size
                if total_uncompressed > MAX_ZIP_UNCOMPRESSED_BYTES:
                    raise DocumentError("SIZE_LIMIT", "Expanded document content exceeds limit.", 413)
                names.add(info.filename)
            if "[Content_Types].xml" not in names:
                raise DocumentError("UNSUPPORTED_FORMAT", "Invalid Office document structure.", 415)
            SafeET.fromstring(archive.read("[Content_Types].xml"))
            if expected_type == "DOCX":
                if "word/document.xml" not in names:
                    raise DocumentError("UNSUPPORTED_FORMAT", "Invalid DOCX document.", 415)
                SafeET.fromstring(archive.read("word/document.xml"))
                return 0
            if "ppt/presentation.xml" not in names:
                raise DocumentError("UNSUPPORTED_FORMAT", "Invalid PPTX presentation.", 415)
            SafeET.fromstring(archive.read("ppt/presentation.xml"))
            slides = sorted(name for name in names if SLIDE_ENTRY_RE.match(name))
            if not slides:
                raise DocumentError("INVALID_DOCUMENT", "PPTX presentation has no slides.", 400)
            if len(slides) > max_pages:
                raise DocumentError("PAGE_LIMIT", f"Document exceeds {max_pages} slides.", 400)
            return len(slides)
    except DocumentError:
        raise
    except zipfile.BadZipFile as exc:
        raise DocumentError("UNSUPPORTED_FORMAT", "Corrupt or invalid Office archive.", 415) from exc
    except Exception as exc:
        raise DocumentError("INVALID_DOCUMENT", "Office document is corrupt or unreadable.", 400) from exc


def _validate_txt(path):
    raw = path.read_bytes()
    if not raw:
        raise DocumentError("INVALID_DOCUMENT", "Text file is empty.", 400)
    if b"\x00" in raw:
        raise DocumentError("UNSUPPORTED_FORMAT", "Binary file is not a valid TXT document.", 415)
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise DocumentError("INVALID_DOCUMENT", "TXT file must be valid UTF-8 text.", 400) from exc
    if not text.strip():
        raise DocumentError("INVALID_DOCUMENT", "Text file has no readable content.", 400)
    return 0


def stage_upload(upload):
    if upload is None:
        raise DocumentError("FILE_REQUIRED", "A supported document file is required.", 400)
    raw_name = str(getattr(upload, "name", "") or "")
    ext = Path(raw_name).suffix.lower()
    key = "incoming/" + uuid.uuid4().hex + (ext if ext in {".pdf", ".docx", ".pptx", ".txt"} else ".bin")
    path = private_path(key)
    path.parent.mkdir(parents=True, exist_ok=True)
    limit = getattr(settings, "DOCUMENTS_MAX_BYTES", 20 * 1024 * 1024)
    max_pages = getattr(settings, "DOCUMENTS_MAX_PAGES", 100)
    size = 0
    digest = hashlib.sha256()
    try:
        with path.open("xb") as stream:
            for chunk in upload.chunks():
                size += len(chunk)
                if size > limit:
                    raise DocumentError("SIZE_LIMIT", "Document exceeds 20 MiB.", 413)
                digest.update(chunk)
                stream.write(chunk)
        with path.open("rb") as stream:
            header = stream.read(1024)
        stripped_header = header.lstrip()
        if stripped_header.startswith(b"%PDF-"):
            file_type = "PDF"
            try:
                reader = PdfReader(path)
                if reader.is_encrypted:
                    raise DocumentError("ENCRYPTED_PDF", "Encrypted PDFs are not supported.", 400)
                count = len(reader.pages)
                if not count:
                    raise DocumentError("INVALID_PDF", "PDF has no pages.", 400)
                if count > max_pages:
                    raise DocumentError("PAGE_LIMIT", f"PDF exceeds {max_pages} pages.", 400)
            except DocumentError:
                raise
            except Exception as exc:
                raise DocumentError("INVALID_PDF", "PDF is corrupt or unreadable.", 400) from exc
        elif header.startswith(b"PK\x03\x04") and ext in {".docx", ".pptx"}:
            file_type = "DOCX" if ext == ".docx" else "PPTX"
            count = _validate_ooxml_zip(path, file_type, max_pages)
        elif ext == ".txt":
            file_type = "TXT"
            count = _validate_txt(path)
        else:
            raise DocumentError("UNSUPPORTED_FORMAT", "Supported formats: PDF, DOCX, PPTX, TXT.", 415)
        return path, size, digest.hexdigest(), count, file_type
    except Exception:
        path.unlink(missing_ok=True)
        raise
