import io
import shutil
import tempfile
import zipfile
from pathlib import Path
from unittest.mock import patch

from django.contrib.auth import get_user_model
from django.core.files.uploadedfile import SimpleUploadedFile
from django.test import Client, TestCase, override_settings
from PIL import Image, ImageDraw, ImageFont
from pypdf import PdfReader
from reportlab.lib.utils import ImageReader
from reportlab.pdfgen.canvas import Canvas
from rest_framework_simplejwt.tokens import RefreshToken

from apps.courses.models import Course, CourseMember
from apps.documents.models import DocumentVersion
from apps.documents.processors.parser import ExtractionError, extract_document, extract_pdf
from apps.documents.services import set_material_policy, set_publication
from apps.documents.storage import private_path
from apps.documents.worker import claim_job, process_job
from common.testing import approved_teacher


def make_minimal_docx(text: str = "Giới thiệu hệ điều hành và lập lịch CPU") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
            "</Types>",
        )
        archive.writestr(
            "_rels/.rels",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="word/document.xml"/>'
            "</Relationships>",
        )
        archive.writestr(
            "word/document.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main">'
            f"<w:body><w:p><w:r><w:t>{text}</w:t></w:r></w:p></w:body>"
            "</w:document>",
        )
    return buf.getvalue()


def make_minimal_pptx(slide_text: str = "Slide 1: Kien truc mang may tinh") -> bytes:
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", compression=zipfile.ZIP_DEFLATED) as archive:
        archive.writestr(
            "[Content_Types].xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
            '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
            '<Default Extension="xml" ContentType="application/xml"/>'
            '<Override PartName="/ppt/presentation.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.presentation.main+xml"/>'
            '<Override PartName="/ppt/slides/slide1.xml" ContentType="application/vnd.openxmlformats-officedocument.presentationml.slide+xml"/>'
            "</Types>",
        )
        archive.writestr(
            "_rels/.rels",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/officeDocument" Target="ppt/presentation.xml"/>'
            "</Relationships>",
        )
        archive.writestr(
            "ppt/presentation.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
            'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships">'
            '<p:sldIdLst><p:sldId id="256" r:id="rId1"/></p:sldIdLst>'
            '<p:sldSz cx="9144000" cy="6858000"/>'
            "</p:presentation>",
        )
        archive.writestr(
            "ppt/_rels/presentation.xml.rels",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
            '<Relationship Id="rId1" Type="http://schemas.openxmlformats.org/officeDocument/2006/relationships/slide" Target="slides/slide1.xml"/>'
            "</Relationships>",
        )
        archive.writestr(
            "ppt/slides/slide1.xml",
            '<?xml version="1.0" encoding="UTF-8"?>'
            '<p:sld xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" '
            'xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
            "<p:cSld><p:spTree>"
            "<p:nvGrpSpPr><p:cNvPr id=\"1\" name=\"\"/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr><p:grpSpPr/>"
            "<p:sp><p:nvSpPr><p:cNvPr id=\"2\" name=\"Title\"/><p:cNvSpPr/><p:nvPr/></p:nvSpPr>"
            "<p:spPr><a:xfrm><a:off x=\"457200\" y=\"457200\"/><a:ext cx=\"8229600\" cy=\"1600000\"/></a:xfrm>"
            "<a:prstGeom prst=\"rect\"><a:avLst/></a:prstGeom></p:spPr>"
            f"<p:txBody><a:bodyPr/><a:lstStyle/><a:p><a:r><a:rPr lang=\"vi-VN\" sz=\"2800\"/><a:t>{slide_text}</a:t></a:r></a:p></p:txBody></p:sp>"
            "</p:spTree></p:cSld></p:sld>",
        )
    return buf.getvalue()


def make_scanned_pdf(text: str = "Hệ thống quản lý học tập thông minh OHAYO 2026") -> bytes:
    img = Image.new("RGB", (1400, 420), "white")
    draw = ImageDraw.Draw(img)
    font = None
    for candidate in (
        "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Regular.ttf",
        "C:/Windows/Fonts/arial.ttf",
    ):
        if Path(candidate).is_file():
            font = ImageFont.truetype(candidate, 44)
            break
    draw.text((50, 140), text, fill="black", font=font)
    buf = io.BytesIO()
    canvas = Canvas(buf)
    canvas.drawImage(ImageReader(img), 30, 480, width=540, height=162)
    canvas.showPage()
    canvas.save()
    return buf.getvalue()


class MultiFormatAndOcrTests(TestCase):
    def setUp(self):
        self.folder = tempfile.TemporaryDirectory()
        self.addCleanup(self.folder.cleanup)
        self.storage = override_settings(DOCUMENTS_STORAGE_ROOT=Path(self.folder.name), DOCUMENTS_OCR_ENABLED=True)
        self.storage.enable()
        self.addCleanup(self.storage.disable)
        User = get_user_model()
        self.teacher = approved_teacher(
            User.objects.create_user(username="mf_teacher", email="teacher@ohayo.local", password="test", role="TEACHER")
        )
        self.student = User.objects.create_user(username="mf_student", email="student@ohayo.local", password="test", role="STUDENT")
        self.course = Course.objects.create(title="Multi-format Course", status="PUBLISHED")
        CourseMember.objects.create(course=self.course, user=self.teacher, role="OWNER", status="ACTIVE")
        CourseMember.objects.create(course=self.course, user=self.student, role="STUDENT", status="ACTIVE")
        self.upload_url = f"/api/courses/{self.course.pk}/documents/"
        self.client = Client()
        self.authenticate(self.teacher)

    def authenticate(self, user):
        self.client.defaults["HTTP_AUTHORIZATION"] = "Bearer " + str(RefreshToken.for_user(user).access_token)

    def test_txt_upload_extract_watermark_view_and_clean_download_policy(self):
        raw_txt = ("Chương 1: Tổng quan về hệ thống LMS thông minh OHAYO.\n"
                   "Nội dung tiếng Việt đầy đủ dấu thanh để kiểm chứng trích xuất và hiển thị.\n") * 25
        upload = SimpleUploadedFile("bai_giang.txt", raw_txt.encode("utf-8"), content_type="text/plain")
        response = self.client.post(self.upload_url, {"title": "Ghi chú TXT", "file": upload}, HTTP_IDEMPOTENCY_KEY="txt-1")
        self.assertEqual(response.status_code, 202, response.content)

        version = DocumentVersion.objects.get()
        self.assertEqual(version.file_type, "TXT")
        self.assertTrue(version.original_storage_key.endswith(".txt"))

        job = claim_job()
        self.assertIsNotNone(job)
        process_job(job)
        job.refresh_from_db()
        version.refresh_from_db()
        self.assertEqual(job.status, "SUCCEEDED", job.error_code)
        self.assertEqual(version.status, "EXTRACTED")
        self.assertEqual(version.watermark_status, "READY")
        self.assertGreaterEqual(version.page_count, 1)
        self.assertFalse(version.ocr_used)
        self.assertTrue(private_path(version.canonical_pdf_key).is_file())
        self.assertEqual(len(PdfReader(private_path(version.canonical_pdf_key)).pages), version.page_count)

        # Publish document under PROTECTED policy
        doc = version.document
        set_publication(self.teacher, doc, True, version.pk)
        self.authenticate(self.student)

        # Student can view canonical watermarked PDF, cannot download original TXT
        view_resp = self.client.get(f"/api/documents/{doc.pk}/view/")
        self.assertEqual(view_resp.status_code, 200)
        self.assertEqual(view_resp["Content-Type"], "application/pdf")
        self.assertTrue(view_resp.content.startswith(b"%PDF-"))
        self.assertEqual(self.client.get(f"/api/documents/{doc.pk}/download/").status_code, 403)

        # Teacher flips to PUBLIC_DOWNLOAD -> student downloads exact clean TXT file
        doc.refresh_from_db()
        set_material_policy(self.teacher, doc, "PUBLIC_DOWNLOAD", doc.policy_revision)
        dl_resp = self.client.get(f"/api/documents/{doc.pk}/download/")
        self.assertEqual(dl_resp.status_code, 200)
        self.assertEqual(dl_resp["Content-Type"], "text/plain; charset=utf-8")
        self.assertEqual(dl_resp.content, raw_txt.encode("utf-8"))

        # Flipping back to PROTECTED blocks download again
        doc.refresh_from_db()
        set_material_policy(self.teacher, doc, "PROTECTED", doc.policy_revision)
        self.assertEqual(self.client.get(f"/api/documents/{doc.pk}/download/").status_code, 403)

    def test_upload_accepts_valid_docx_and_pptx_and_rejects_forged_archives(self):
        docx = SimpleUploadedFile("lecture.docx", make_minimal_docx())
        resp_docx = self.client.post(self.upload_url, {"title": "Bài giảng DOCX", "file": docx}, HTTP_IDEMPOTENCY_KEY="docx-1")
        self.assertEqual(resp_docx.status_code, 202, resp_docx.content)
        self.assertEqual(DocumentVersion.objects.get(pk=resp_docx.json()["version_id"]).file_type, "DOCX")

        pptx = SimpleUploadedFile("slides.pptx", make_minimal_pptx())
        resp_pptx = self.client.post(self.upload_url, {"title": "Slide PPTX", "file": pptx}, HTTP_IDEMPOTENCY_KEY="pptx-1")
        self.assertEqual(resp_pptx.status_code, 202, resp_pptx.content)
        pptx_version = DocumentVersion.objects.get(pk=resp_pptx.json()["version_id"])
        self.assertEqual(pptx_version.file_type, "PPTX")
        self.assertEqual(pptx_version.page_count, 1)

        # Reject fake DOCX (plain text with .docx extension)
        fake_docx = SimpleUploadedFile("fake.docx", b"not a zip file")
        self.assertEqual(self.client.post(self.upload_url, {"file": fake_docx}, HTTP_IDEMPOTENCY_KEY="fake-docx").status_code, 415)

        # Reject binary TXT (contains NUL byte)
        bin_txt = SimpleUploadedFile("binary.txt", b"hello\x00world")
        self.assertEqual(self.client.post(self.upload_url, {"file": bin_txt}, HTTP_IDEMPOTENCY_KEY="bin-txt").status_code, 415)

    def test_selective_ocr_only_runs_on_scanned_pages_and_rejects_blank_scans(self):
        scanned = Path(self.folder.name) / "scanned.pdf"
        scanned.write_bytes(make_scanned_pdf("HELLO SCANNED CONTENT"))

        # Mocked selective OCR: verifies ocr_enabled=True extracts text and marks ocr_enabled
        with patch("apps.documents.processors.parser.ocr_pdf_pages", return_value={1: ("Nội dung nhận dạng từ trang quét tiếng Việt", ("OCR_PAGE",))}) as mocked_ocr:
            result = extract_pdf(scanned, ocr_enabled=True)
        mocked_ocr.assert_called_once()
        self.assertTrue(result.ocr_enabled)
        self.assertEqual(result.page_count, 1)
        self.assertIn("tiếng Việt", result.pages[0].text)
        self.assertIn("OCR_PAGE", result.pages[0].warnings)

        # Blank/low-quality OCR scan must fail with OCR_LOW_QUALITY instead of succeeding
        with patch("apps.documents.processors.parser.ocr_pdf_pages", return_value={1: ("a", ("OCR_PAGE", "OCR_LOW_TEXT"))}):
            with self.assertRaises(ExtractionError) as ctx:
                extract_pdf(scanned, ocr_enabled=True, ocr_min_chars=10)
        self.assertEqual(ctx.exception.code, "OCR_LOW_QUALITY")

        # Text-layer PDF must NEVER invoke OCR even when ocr_enabled=True
        text_pdf = Path(self.folder.name) / "text.pdf"
        c = Canvas(str(text_pdf))
        c.drawString(50, 750, "NATIVE TEXT LAYER PAGE")
        c.showPage()
        c.save()
        with patch("apps.documents.processors.parser.ocr_pdf_pages") as mocked_ocr_unused:
            text_result = extract_pdf(text_pdf, ocr_enabled=True)
        mocked_ocr_unused.assert_not_called()
        self.assertFalse(text_result.ocr_enabled)

    def test_real_libreoffice_and_tesseract_when_available_in_environment(self):
        if shutil.which("soffice") or shutil.which("libreoffice"):
            docx_path = Path(self.folder.name) / "real.docx"
            docx_path.write_bytes(make_minimal_docx("Kien truc may tinh va he dieu hanh"))
            canon_docx = Path(self.folder.name) / "real_docx.pdf"
            res_docx = extract_document(docx_path, file_type="DOCX", canonical_pdf_out=canon_docx)
            self.assertEqual(res_docx.page_count, 1)
            self.assertIn("Kien truc", res_docx.pages[0].text)
            self.assertTrue(canon_docx.is_file())

            pptx_path = Path(self.folder.name) / "real.pptx"
            pptx_path.write_bytes(make_minimal_pptx("Slide 1: Giao thuc mang TCP IP"))
            canon_pptx = Path(self.folder.name) / "real_pptx.pdf"
            res_pptx = extract_document(pptx_path, file_type="PPTX", canonical_pdf_out=canon_pptx)
            self.assertEqual(res_pptx.page_count, 1)
            self.assertIn("TCP", res_pptx.pages[0].text)
            self.assertTrue(canon_pptx.is_file())

        if shutil.which("tesseract") and shutil.which("pdftoppm"):
            scanned_path = Path(self.folder.name) / "real_scan.pdf"
            scanned_path.write_bytes(make_scanned_pdf("Hệ thống học tập OHAYO 2026"))
            res_ocr = extract_document(scanned_path, file_type="PDF", ocr_enabled=True)
            self.assertTrue(res_ocr.ocr_enabled)
            self.assertEqual(res_ocr.page_count, 1)
            self.assertIn("OHAYO", res_ocr.pages[0].text.upper())
            self.assertIn("học tập", res_ocr.pages[0].text.lower())
