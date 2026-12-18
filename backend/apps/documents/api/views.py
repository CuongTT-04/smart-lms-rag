"""JWT-only document API. Course models and authorization are supplied by A."""
import io
import json
import hashlib
import uuid
from django.db import transaction
from django.db.models import Q
from django.http import HttpResponse
from django.core.exceptions import ObjectDoesNotExist, ValidationError
from django.utils.decorators import method_decorator
from rest_framework.views import APIView
from rest_framework.response import Response
from rest_framework.permissions import IsAuthenticated
from rest_framework.pagination import PageNumberPagination
from apps.users.authentication import VersionedJWTAuthentication
from apps.users.teaching_access import TeacherNotApproved
from drf_spectacular.utils import extend_schema, extend_schema_view, OpenApiParameter
from drf_spectacular.types import OpenApiTypes
from .serializers import DocumentUploadRequest, DocumentRetryRequest
from ..access import course_model, require_access, require_session_access
from ..exceptions import DocumentError
from ..models import KnowledgeDocument
from ..services import upload_document, retry_ingestion, remove_document, set_publication, set_material_policy
from ..storage import CONTENT_TYPES, private_path
from ..processors.watermark import watermarked_pdf_bytes


def operation_payload(op):
    return {"document_id": str(op.document_id), "version_id": str(op.version_id),
            "job_id": str(op.job_id), "extraction_status": op.version.status,
            "indexing_status":"NOT_STARTED",
            "rag_ready": op.version.status=="READY" and op.version.indexed_at is not None}


def material_payload(document):
    return {"document_id":str(document.pk),"is_published":document.is_published,"ai_allowed":document.ai_allowed,
            "published_version_id":str(document.published_version_id) if document.published_version_id else None,
            "material_policy":document.material_policy,"policy_revision":document.policy_revision}


def view_status(version):
    if version is None:return "NOT_STARTED"
    if version.watermark_status=="READY" and (not version.watermarked_view_key or not private_path(version.watermarked_view_key).is_file()):
        return "FAILED"
    return version.watermark_status


def is_manager(user,course):
    try:require_access(user,course,manage=True);return True
    except DocumentError as exc:
        if exc.status!=404:raise
        return False


class DocumentAPIView(APIView):
    authentication_classes = [VersionedJWTAuthentication]
    permission_classes = [IsAuthenticated]

    def finalize_response(self, request, response, *args, **kwargs):
        response = super().finalize_response(request, response, *args, **kwargs)
        if request.method == "GET" and "Cache-Control" not in response:
            response["Cache-Control"] = "private, no-store"
        return response

    def handle_exception(self, exc):
        if isinstance(exc, TeacherNotApproved):
            return Response({'error': {'code': exc.code, 'message': exc.message},
                             'request_id': str(uuid.uuid4())}, status=403)
        if isinstance(exc, DocumentError):
            return Response({"error": {"code": exc.code, "message": exc.message},
                             "request_id": str(uuid.uuid4())}, status=exc.status)
        if isinstance(exc, (ObjectDoesNotExist, ValidationError, ValueError)):
            return Response({"error": {"code": "NOT_FOUND", "message": "Resource unavailable."},
                             "request_id": str(uuid.uuid4())}, status=404)
        response = super().handle_exception(exc)
        code = "AUTH_REQUIRED" if response.status_code == 401 else "INVALID_REQUEST"
        response.data = {"error": {"code": code, "message": "Authentication required." if code == "AUTH_REQUIRED" else "Invalid request."},
                         "request_id": str(uuid.uuid4())}
        return response

    def document(self, request, document_id, manage=False):
        document = KnowledgeDocument.objects.select_related("course").get(pk=document_id, removed_at__isnull=True)
        require_access(request.user, document.course, manage=manage)
        if document.session_id:require_session_access(request.user,document.session,document.course,manage=manage)
        if not manage and not document.is_published:
            require_access(request.user, document.course, manage=True)
        return document

    def version(self, request, document):
        version_id = request.data.get("version_id") if request.method == "POST" else request.query_params.get("version_id")
        queryset = document.versions.filter(removed_at__isnull=True)
        if not is_manager(request.user,document.course):
            queryset=queryset.filter(pk=document.published_version_id)
        version = queryset.get(pk=version_id) if version_id else queryset.order_by("-version_number").first()
        if version is None:
            raise DocumentError("NOT_FOUND", "Version unavailable.", 404)
        return version


class CourseDocumentsView(DocumentAPIView):
    def session(self, request, course, session_id, manage=False):
        if not session_id:return None
        from apps.courses.models import ClassroomSession
        session=ClassroomSession.objects.select_related('classroom__course').get(pk=session_id, classroom__course_id=course.pk)
        require_session_access(request.user, session, course, manage=manage)
        return session

    @extend_schema(tags=["Documents"], summary='Tải học liệu PDF lên', description='Chủ khóa học tải PDF tối đa 20 MiB và 100 trang. Tệp được lưu riêng tư và xử lý nền; học liệu mới chưa công bố, mặc định được bảo vệ.',
                   request={"multipart/form-data": DocumentUploadRequest}, responses={202: OpenApiTypes.OBJECT, 401: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT},
                   parameters=[OpenApiParameter("Idempotency-Key", str, OpenApiParameter.HEADER, required=True)])
    def post(self, request, course_id):
        course = course_model().objects.get(pk=course_id)
        session = self.session(request, course, request.data.get("session_id"), manage=True)
        op = upload_document(request.user, course, request.FILES.get("file"), request.data.get("title"), request.headers.get("Idempotency-Key"), session=session)
        return Response(operation_payload(op), status=202)

    @extend_schema(tags=["Documents"], summary='Danh sách học liệu', description='Trả học liệu theo quyền khóa học hoặc buổi học. Học viên chỉ thấy bản đang công bố trong buổi đã hoàn tất và lớp còn quyền. Không trả học liệu của buổi/lớp đã gỡ hoặc đường dẫn lưu trữ riêng tư.',
                   responses={200: OpenApiTypes.OBJECT, 401: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT})
    def get(self, request, course_id):
        course = course_model().objects.get(pk=course_id)
        require_access(request.user, course)
        documents = KnowledgeDocument.objects.filter(course=course, removed_at__isnull=True).filter(
            Q(session__isnull=True) | Q(session__removed_at__isnull=True, session__classroom__removed_at__isnull=True)
        ).order_by("-created_at")
        session=self.session(request, course, request.query_params.get('session_id'))
        if session:documents=documents.filter(session=session)
        elif request.query_params.get('scope')=='course':documents=documents.filter(session__isnull=True)
        try:
            require_access(request.user, course, manage=True)
        except DocumentError as exc:
            if exc.status != 404: raise
            from apps.courses.models import Enrollment
            rooms=Enrollment.objects.filter(student__user=request.user,status__in=['ACTIVE','COMPLETED'],classroom__course_id=course.pk).values('classroom_id')
            documents = documents.filter(is_published=True,published_version__isnull=False,
                published_version__removed_at__isnull=True).filter(
                    Q(session__isnull=True) | Q(session__classroom_id__in=rooms, session__is_draft=False))
        paginator = PageNumberPagination()
        page = paginator.paginate_queryset(documents, request)
        rows = []
        for document in page:
            version = (document.versions.filter(removed_at__isnull=True).order_by("-version_number").first()
                       if is_manager(request.user,course) else document.published_version)
            job = version.jobs.filter(job_type='EXTRACT').order_by("-created_at").first() if version else None
            index_job = version.jobs.filter(job_type='INDEX').order_by("-created_at").first() if version else None
            rows.append({"document_id": str(document.pk), "title": document.title,"session_id":str(document.session_id) if document.session_id else None,
                **material_payload(document),
                "watermark_status":view_status(version),
                "version_id": str(version.pk) if version else None,
                "file_name": version.file_name if version else None,
                "file_type": version.file_type if version else None,
                "ocr_used": bool(version.ocr_used) if version else False,
                "page_count": version.page_count if version else None,
                "extraction_status": version.status if version else "NOT_STARTED",
                "error_code": job.error_code if job else "",
                "indexing_status":index_job.status if index_job else "NOT_STARTED",
                "indexing_error_code":index_job.error_code if index_job else "",
                "indexing_retry_pending":bool(index_job and index_job.status=='FAILED' and index_job.attempt_count<3),
                "rag_ready": bool(version and version.status=="READY" and version.indexed_at is not None)})
        return paginator.get_paginated_response(rows)



class DocumentStatusView(DocumentAPIView):
    @extend_schema(tags=["Documents"], responses={200: OpenApiTypes.OBJECT},
                   parameters=[OpenApiParameter("version_id", OpenApiTypes.UUID)], summary='Xem trạng thái xử lý học liệu', description='Trả trạng thái trích xuất, bản xem và chính sách của phiên bản học liệu. Học viên chỉ truy cập bản đang công bố.')
    def get(self, request, document_id):
        document = self.document(request, document_id)
        version = self.version(request, document)
        job = version.jobs.filter(job_type='EXTRACT').order_by("-created_at").first()
        index_job = version.jobs.filter(job_type='INDEX').order_by("-created_at").first()
        return Response({"document_id": str(document.pk), "version_id": str(version.pk),
            "extraction_status": version.status, "pipeline_status": version.status,
            "page_count": version.page_count, "file_name": version.file_name,
            "file_type": version.file_type, "ocr_used": bool(version.ocr_used),
            "job_status": job.status if job else None, "error_code": job.error_code if job else "",
            "extracted_at": version.extracted_at, "indexed_at": version.indexed_at,
            "watermark_status":view_status(version),
            **material_payload(document),
            "indexing_status":index_job.status if index_job else "NOT_STARTED",
            "indexing_error_code":index_job.error_code if index_job else "",
            "indexing_retry_pending":bool(index_job and index_job.status=='FAILED' and index_job.attempt_count<3),
            "rag_ready": version.status=="READY" and version.indexed_at is not None})


class DocumentVersionsView(DocumentAPIView):
    @extend_schema(tags=["Documents"], request={"multipart/form-data": DocumentUploadRequest}, responses={202: OpenApiTypes.OBJECT},
                   parameters=[OpenApiParameter("Idempotency-Key", str, OpenApiParameter.HEADER, required=True)], summary='Thay PDF bằng phiên bản mới', description='Chủ khóa học tải PDF thay thế và tạo tác vụ xử lý. Bản đang công bố được giữ đến khi phiên bản mới được công bố.')
    def post(self, request, document_id):
        document = self.document(request, document_id, manage=True)
        op = upload_document(request.user, document.course, request.FILES.get("file"), document.title,
                             request.headers.get("Idempotency-Key"), document=document)
        return Response(operation_payload(op), status=202)


class DocumentRetryView(DocumentAPIView):
    @extend_schema(tags=["Documents"], request=DocumentRetryRequest, responses={202: OpenApiTypes.OBJECT},
                   parameters=[OpenApiParameter("Idempotency-Key", str, OpenApiParameter.HEADER, required=True)], summary='Xử lý lại học liệu', description='Chủ khóa học yêu cầu trích xuất hoặc tạo lại bản xem khi xử lý thất bại. Dùng khóa idempotency để tránh tạo tác vụ trùng.')
    def post(self, request, document_id):
        document = self.document(request, document_id, manage=True)
        if not request.data.get("version_id"):
            raise DocumentError("VERSION_REQUIRED", "Provide version_id.", 400)
        version = self.version(request, document)
        op = retry_ingestion(request.user, document, version, request.headers.get("Idempotency-Key"))
        return Response(operation_payload(op), status=202)


class DocumentDetailView(DocumentAPIView):
    @extend_schema(tags=["Documents"], summary='Đổi tên học liệu', request=OpenApiTypes.OBJECT, responses={200: OpenApiTypes.OBJECT}, description='Chủ khóa học đổi tên học liệu tối đa 255 ký tự. Không thay đổi tệp PDF hoặc tạo phiên bản mới.')
    def patch(self, request, document_id):
        document = self.document(request, document_id, manage=True)
        title = request.data.get("title")
        if set(request.data) != {"title"} or not isinstance(title, str) or not title.strip() or len(title.strip()) > 255:
            raise DocumentError("INVALID_TITLE", "A title of 1 to 255 characters is required.", 400)
        document.title = title.strip()
        document.save(update_fields=["title", "updated_at"])
        return Response({"document_id": str(document.pk), "title": document.title})

    @extend_schema(tags=["Documents"], responses={204: None}, summary='Gỡ học liệu', description='Chủ khóa học gỡ học liệu, thu hồi công bố và hủy tác vụ đang chờ. Học liệu không còn được truy cập qua API.')
    def delete(self, request, document_id):
        document = self.document(request, document_id, manage=True)
        remove_document(request.user, document)
        return Response(status=204)


class DocumentExtractionView(DocumentAPIView):
    @extend_schema(tags=["Documents"], responses={200: OpenApiTypes.OBJECT},
                   parameters=[OpenApiParameter("version_id", OpenApiTypes.UUID)], summary='Xem văn bản đã trích xuất', description='Trả văn bản theo trang của phiên bản đã xử lý mà tài khoản được phép xem. Học viên chỉ đọc bản đang công bố.')
    def get(self, request, document_id):
        document = self.document(request, document_id, manage=True)
        version = self.version(request, document)
        if version.status not in {"EXTRACTED", "READY"} or not version.extracted_storage_key:
            raise DocumentError("EXTRACTION_NOT_READY", "Extraction is not available.", 409)
        try:
            payload = json.loads(private_path(version.extracted_storage_key).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise DocumentError("EXTRACTION_UNAVAILABLE", "Extraction is unavailable.", 503) from exc
        for key, value in (("course_id", document.course_id), ("document_id", document.pk), ("version_id", version.pk)):
            if payload.get(key) != str(value):
                raise DocumentError("EXTRACTION_UNAVAILABLE", "Extraction scope mismatch.", 503)
        self.document(request, document_id, manage=True)
        version.refresh_from_db()
        if version.removed_at:
            raise DocumentError("NOT_FOUND", "Resource unavailable.", 404)
        return Response(payload)


class DocumentPublicationView(DocumentAPIView):
    @extend_schema(tags=["Documents"],request=OpenApiTypes.OBJECT,responses={200:OpenApiTypes.OBJECT}, summary='Công bố hoặc thu hồi học liệu', description='Chủ khóa học công bố phiên bản đã trích xuất và có bản xem sẵn sàng, hoặc thu hồi công bố. Học viên chỉ xem bản được công bố.')
    def patch(self,request,document_id):
        document=self.document(request,document_id,manage=True)
        if set(request.data)-{"is_published","version_id"}:raise DocumentError("INVALID_PUBLICATION","Unknown publication fields.",400)
        document=set_publication(request.user,document,request.data.get("is_published"),request.data.get("version_id"))
        return Response(material_payload(document))


class DocumentAIAccessView(DocumentAPIView):
    @extend_schema(tags=["Documents"], summary="Cho phép hoặc thu hồi quyền sử dụng học liệu của Ayo",
                   request={"type": "object", "required": ["ai_allowed"], "additionalProperties": False,
                            "properties": {"ai_allowed": {"type": "boolean"}}},
                   responses={200: OpenApiTypes.OBJECT})
    @transaction.atomic
    def patch(self, request, document_id):
        document = self.document(request, document_id, manage=True)
        if (not isinstance(request.data, dict) or set(request.data) != {"ai_allowed"}
                or type(request.data["ai_allowed"]) is not bool):
            raise DocumentError("INVALID_POLICY", "Provide ai_allowed as boolean.", 400)
        document.ai_allowed = request.data["ai_allowed"]
        document.save(update_fields=["ai_allowed", "updated_at"])
        return Response({"document_id": str(document.pk), "ai_allowed": document.ai_allowed})


class DocumentPolicyView(DocumentAPIView):
    @extend_schema(tags=["Documents"],request=OpenApiTypes.OBJECT,responses={200:OpenApiTypes.OBJECT}, summary='Đổi quyền tải học liệu', description='Chủ khóa học đổi PROTECTED/PUBLIC_DOWNLOAD với policy_revision hiện tại. Cho phép hoặc chặn học viên tải bản sạch; revision cũ trả 409.')
    def patch(self,request,document_id):
        document=self.document(request,document_id,manage=True)
        if set(request.data)-{"material_policy","policy_revision"}:raise DocumentError("INVALID_POLICY","Unknown policy fields.",400)
        document=set_material_policy(request.user,document,request.data.get("material_policy"),request.data.get("policy_revision"))
        return Response(material_payload(document))


@method_decorator(transaction.non_atomic_requests, name="dispatch")
class DocumentViewView(DocumentAPIView):
    download=False

    @extend_schema(tags=["Documents"],responses={(200,"application/pdf"):OpenApiTypes.BINARY},
                   parameters=[OpenApiParameter('expected_version_id', OpenApiTypes.UUID, description='Phiên bản nguồn trích dẫn cần khớp; trả 409 nếu bản được phép xem đã thay đổi.')],
                   summary='Xem tài liệu PDF', description='Trả PDF để xem theo quyền truy cập: watermark email của người xem khi bảo vệ, bản sạch khi cho phép tải. Học viên chỉ xem bản đang công bố.')
    def get(self,request,document_id):
        # Never hold row locks across disk I/O or PDF watermarking; revalidate live DB state before returning bytes.
        document=KnowledgeDocument.objects.select_related("course","session__classroom").get(pk=document_id,removed_at__isnull=True)
        request.user.refresh_from_db();require_access(request.user,document.course)
        if document.session_id:require_session_access(request.user,document.session,document.course)
        manager=is_manager(request.user,document.course)
        if not manager and not document.is_published:raise DocumentError("NOT_FOUND","Resource unavailable.",404)
        version=document.published_version
        if manager and (self.download or request.query_params.get("version_id")):
            version=self.version(request,document)
        if version is None and manager:version=self.version(request,document)
        expected=request.query_params.get('expected_version_id')
        if expected:
            try: expected=str(uuid.UUID(expected))
            except (ValueError,TypeError,AttributeError) as exc:
                raise DocumentError('INVALID_REQUEST','Mã phiên bản không hợp lệ.',400) from exc
            if not version or str(version.pk)!=expected:
                raise DocumentError('SCOPE_CHANGED','Phiên bản nguồn trích dẫn đã thay đổi.',409)
        if not version or version.removed_at:raise DocumentError("VIEW_NOT_READY","No view version available.",409)
        if self.download and not manager and document.material_policy!="PUBLIC_DOWNLOAD":raise DocumentError("DOWNLOAD_DISABLED","Clean download is disabled.",403)
        protected=not self.download and document.material_policy=="PROTECTED"
        if not (self.download and manager) and (version.status not in {"EXTRACTED","READY"} or (protected and version.watermark_status!="READY")):
            raise DocumentError("VIEW_NOT_READY","View is not ready.",409)
        if self.download:
            key = version.original_storage_key
            checksum = version.checksum_sha256
            if not key:
                raise DocumentError("VIEW_UNAVAILABLE", "File unavailable.", 503)
            try:
                content = private_path(key).read_bytes()
            except OSError as exc:
                raise DocumentError("VIEW_UNAVAILABLE", "File unavailable.", 503) from exc
            if hashlib.sha256(content).hexdigest() != checksum:
                raise DocumentError("VIEW_UNAVAILABLE", "Source checksum mismatch.", 503)
            response_content_type = CONTENT_TYPES.get((version.file_type or "PDF").upper(), "application/octet-stream")
        else:
            clean_pdf_key = version.canonical_pdf_key or version.original_storage_key
            clean_pdf_checksum = version.canonical_pdf_sha256 if version.canonical_pdf_key else version.checksum_sha256
            if (version.file_type or "PDF").upper() != "PDF" and not version.canonical_pdf_key:
                raise DocumentError("VIEW_NOT_READY", "View is not ready.", 409)
            key = version.watermarked_view_key if protected else clean_pdf_key
            checksum = version.watermarked_sha256 if protected else clean_pdf_checksum
            if not key:
                raise DocumentError("VIEW_UNAVAILABLE", "View unavailable.", 503)
            try:
                content = private_path(key).read_bytes()
            except OSError as exc:
                raise DocumentError("VIEW_UNAVAILABLE", "View unavailable.", 503) from exc
            if hashlib.sha256(content).hexdigest() != checksum:
                raise DocumentError("VIEW_UNAVAILABLE", "View checksum mismatch.", 503)
            if protected:
                # Build from the verified clean PDF source, never layer a viewer identity over a shared watermark.
                try:
                    source = private_path(clean_pdf_key).read_bytes()
                except OSError as exc:
                    raise DocumentError("VIEW_UNAVAILABLE", "View unavailable.", 503) from exc
                if hashlib.sha256(source).hexdigest() != clean_pdf_checksum:
                    raise DocumentError("VIEW_UNAVAILABLE", "Source checksum mismatch.", 503)
                identity = request.user.email.strip() or request.user.username
                try:
                    content = watermarked_pdf_bytes(io.BytesIO(source), document.pk, version.version_number, identity)
                except Exception as exc:
                    raise DocumentError("VIEW_UNAVAILABLE", "Personalized view unavailable.", 503) from exc
            response_content_type = "application/pdf"
        # Reload relations: cached session/course/version/policy objects may predate a revocation during file I/O.
        request.user.refresh_from_db()
        document = self.document(request, document.pk)
        version.refresh_from_db()
        final_manager = is_manager(request.user, document.course)
        if version.removed_at:
            raise DocumentError("NOT_FOUND", "Resource unavailable.", 404)
        if not final_manager and document.published_version_id != version.pk:
            raise DocumentError("SCOPE_CHANGED", "Phiên bản nguồn trích dẫn đã thay đổi.", 409)
        if expected and str(version.pk) != expected:
            raise DocumentError("SCOPE_CHANGED", "Phiên bản nguồn trích dẫn đã thay đổi.", 409)
        if self.download and not final_manager and document.material_policy != "PUBLIC_DOWNLOAD":
            raise DocumentError("DOWNLOAD_DISABLED", "Clean download is disabled.", 403)
        if not self.download and not protected and not final_manager and document.material_policy == "PROTECTED":
            raise DocumentError("SCOPE_CHANGED", "Chính sách bảo vệ học liệu đã thay đổi.", 409)
        response = HttpResponse(content, content_type=response_content_type)
        from django.utils.http import content_disposition_header
        response["Content-Disposition"]=content_disposition_header(self.download,version.file_name)
        response["Cache-Control"]="private, no-store"
        response["X-Content-Type-Options"]="nosniff"
        response["X-Document-Version"]=str(version.pk)
        response["X-Policy-Revision"]=str(document.policy_revision)
        return response


@extend_schema_view(get=extend_schema(summary='Tải PDF bản sạch', description='Giáo viên phụ trách luôn tải được bản gốc, kể cả đang xử lý. Học viên chỉ tải bản đang công bố khi chính sách là PUBLIC_DOWNLOAD.'))
class DocumentDownloadView(DocumentViewView):
    download=True
