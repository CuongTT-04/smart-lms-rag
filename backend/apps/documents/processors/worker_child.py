"""Subprocess conversion boundary; writes no document content to stdout."""
import json
import sys
from dataclasses import asdict
from pathlib import Path
from .parser import extract_document, ExtractionError


def main():
    args = sys.argv[1:]
    source, output, max_pages, max_bytes = args[:4]
    file_type = args[4] if len(args) > 4 else "PDF"
    canonical_out = Path(args[5]) if len(args) > 5 and args[5] else None
    ocr_enabled = (args[6] == "1") if len(args) > 6 else False
    ocr_lang = args[7] if len(args) > 7 and args[7] else "vie+eng"
    ocr_dpi = int(args[8]) if len(args) > 8 and args[8] else 220
    ocr_min_chars = int(args[9]) if len(args) > 9 and args[9] else 10
    try:
        result = extract_document(
            Path(source),
            file_type=file_type,
            canonical_pdf_out=canonical_out,
            max_pages=int(max_pages),
            max_bytes=int(max_bytes),
            ocr_enabled=ocr_enabled,
            ocr_lang=ocr_lang,
            ocr_dpi=ocr_dpi,
            ocr_min_chars=ocr_min_chars,
        )
        payload = asdict(result)
        code = 0
    except ExtractionError as exc:
        payload = {"error_code": exc.code}
        code = 1
    except Exception:
        payload = {"error_code": "CONVERSION_FAILED"}
        code = 1
    Path(output).write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    return code


if __name__ == "__main__":
    raise SystemExit(main())
