from django.conf import settings
from django.core.exceptions import ValidationError as DjangoValidationError
from django.db import IntegrityError
from django.db.models import Q
from django.middleware.csrf import get_token, rotate_token
from django.utils import timezone
from django.utils.decorators import method_decorator
from django.views.decorators.cache import never_cache
from django.views.decorators.csrf import ensure_csrf_cookie
from drf_spectacular.utils import OpenApiResponse, extend_schema
from rest_framework import status
from rest_framework.exceptions import AuthenticationFailed, ValidationError
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.parsers import MultiPartParser, FormParser
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import AccessToken, RefreshToken
from rest_framework_simplejwt.settings import api_settings as jwt_settings
from rest_framework_simplejwt.utils import get_md5_hash_password

from apps.users.authentication import issue_refresh_token, validate_token_auth_version
from apps.users.csrf import enforce_csrf_and_origin
from apps.users.email_verification import (
    EmailVerificationDeliveryError, EmailVerificationRateLimited,
    confirm_email_verification, send_email_verification,
)
from apps.users.models import User
from apps.users.avatars import upload_avatar
from apps.users.rate_limit import check_and_increment, check_counter, clear_counter, client_ip
from apps.users.services import authenticate_user, register_user, request_password_reset, confirm_password_reset, update_user_profile
from apps.users.throttles import PasswordResetRequestThrottle, PasswordResetEmailThrottle, PasswordResetConfirmThrottle
from common.schema import AVATAR_BAD_REQUEST, FORBIDDEN, LOGIN_BAD_REQUEST, REGISTER_BAD_REQUEST, RESET_BAD_REQUEST, USER_UPDATE_BAD_REQUEST, DetailSerializer, UNAUTHORIZED
from common.schema import EMAIL_VERIFICATION_BAD_REQUEST

from .serializers import (
    CurrentUserSerializer, LoginResponseSerializer, LoginSerializer,
    RegistrationSerializer, RegistrationResponseSerializer, SessionResponseSerializer, TokenRefreshResponseSerializer, UserSerializer,
    PasswordResetRequestSerializer, PasswordResetConfirmSerializer,
    PasswordResetResponseSerializer,
    UserUpdateSerializer, UserUpdateResponseSerializer,
    AvatarUploadSerializer,
    CsrfTokenResponseSerializer,
    EmailVerificationConfirmSerializer,
    EmailVerificationConfirmResponseSerializer,
    EmailVerificationSendResponseSerializer,
)


def set_refresh_cookie(response, refresh):
    response.set_cookie(
        settings.JWT_REFRESH_COOKIE_NAME,
        str(refresh),
        max_age=int(settings.SIMPLE_JWT["REFRESH_TOKEN_LIFETIME"].total_seconds()),
        httponly=True,
        secure=settings.JWT_REFRESH_COOKIE_SECURE,
        samesite=settings.JWT_REFRESH_COOKIE_SAMESITE,
        path=settings.JWT_REFRESH_COOKIE_PATH,
    )


def clear_refresh_cookie(response):
    response.delete_cookie(
        settings.JWT_REFRESH_COOKIE_NAME,
        path=settings.JWT_REFRESH_COOKIE_PATH,
        samesite=settings.JWT_REFRESH_COOKIE_SAMESITE,
    )


def refresh_unauthorized(detail):
    response = Response({"detail": detail}, status=status.HTTP_401_UNAUTHORIZED)
    clear_refresh_cookie(response)
    return response


def active_user_from_access(access):
    try:
        user = User.objects.get(pk=access["user_id"])
    except (User.DoesNotExist, KeyError) as error:
        raise AuthenticationFailed("Account unavailable.") from error
    validate_token_auth_version(user, access)
    if jwt_settings.CHECK_REVOKE_TOKEN and access.get(jwt_settings.REVOKE_TOKEN_CLAIM) != get_md5_hash_password(user.password):
        raise AuthenticationFailed("Password changed; sign in again.")
    return user


@method_decorator(never_cache, name="dispatch")
@method_decorator(ensure_csrf_cookie, name="get")
class CsrfTokenView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="users_csrf", tags=["Authentication"],
        summary="Lấy cookie CSRF cho trình duyệt", auth=[], request=None,
        description="Thiết lập cookie csrftoken và trả mã CSRF hiện tại để trình duyệt gửi trong header X-CSRFToken.",
        responses={200: CsrfTokenResponseSerializer},
    )
    def get(self, request):
        return Response({"csrfToken": get_token(request._request)})


@method_decorator(never_cache, name="dispatch")
class EmailVerificationSendView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="users_email_verification_send", tags=["Authentication"],
        summary="Gửi lại liên kết xác minh email", request=None,
        description="Gửi liên kết xác minh dùng một lần (hạn 24 giờ) tới email đang lưu trên server. Giới hạn 3 lần/giờ và cách nhau 60 giây.",
        responses={200: EmailVerificationSendResponseSerializer, 400: EMAIL_VERIFICATION_BAD_REQUEST, 401: UNAUTHORIZED, 429: DetailSerializer, 503: DetailSerializer},
    )
    def post(self, request):
        try:
            result = send_email_verification(actor=request.user)
        except EmailVerificationRateLimited as error:
            response = Response({"detail": error.detail}, status=status.HTTP_429_TOO_MANY_REQUESTS)
            response["Retry-After"] = str(error.retry_after)
            return response
        except EmailVerificationDeliveryError as error:
            return Response({"detail": error.detail}, status=status.HTTP_503_SERVICE_UNAVAILABLE)
        except DjangoValidationError as error:
            raise ValidationError(error.message_dict) from error
        detail = (
            "Email is already verified."
            if result["already_verified"]
            else "Verification instructions have been sent to your registered email address."
        )
        return Response({"detail": detail, **result})


@method_decorator(never_cache, name="dispatch")
class EmailVerificationConfirmView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="users_email_verification_confirm", tags=["Authentication"],
        summary="Xác nhận liên kết xác minh email", auth=[], request=EmailVerificationConfirmSerializer,
        description="Xác thực token một lần từ email và đánh dấu tài khoản đã xác minh email.",
        responses={200: EmailVerificationConfirmResponseSerializer, 400: RESET_BAD_REQUEST},
    )
    def post(self, request):
        serializer = EmailVerificationConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            confirm_email_verification(**serializer.validated_data)
        except DjangoValidationError as error:
            raise ValidationError(error.message_dict) from error
        return Response({"detail": "Email verified successfully.", "email_verified": True})


@method_decorator(never_cache, name="dispatch")
class RegisterView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="users_register", tags=["Authentication"], summary='Đăng ký tài khoản học viên hoặc giáo viên',
        description='Tạo tài khoản học viên hoặc giáo viên. Chọn vai trò, nhập thông tin và xác nhận mật khẩu; sau đó đăng nhập để sử dụng.',
        request=RegistrationSerializer, auth=[],
        responses={201: RegistrationResponseSerializer, 400: REGISTER_BAD_REQUEST},
    )
    def post(self, request):
        serializer = RegistrationSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            user = register_user(**serializer.validated_data)
        except DjangoValidationError as error:
            raise ValidationError(error.message_dict if hasattr(error, 'message_dict') else error.messages) from error
        except IntegrityError as error:
            identifiers = serializer.validated_data
            if User.objects.filter(
                Q(username__iexact=identifiers["username"]) | Q(email__iexact=identifiers["email"])
            ).exists():
                raise ValidationError({"detail": "Username or email is already registered."}) from error
            raise
        # Registration has committed. A delivery failure must not prompt a duplicate signup.
        sent = False
        if settings.EMAIL_BACKEND not in (
            "django.core.mail.backends.console.EmailBackend",
            "django.core.mail.backends.dummy.EmailBackend",
        ):
            try:
                result = send_email_verification(actor=user)
                sent = not result["already_verified"]
            except (EmailVerificationDeliveryError, EmailVerificationRateLimited, DjangoValidationError):
                pass
        return Response(
            {"user": UserSerializer(user).data, "verification_email_sent": sent},
            status=status.HTTP_201_CREATED,
        )


@method_decorator(never_cache, name="dispatch")
class PasswordResetRequestView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [PasswordResetRequestThrottle, PasswordResetEmailThrottle]

    @extend_schema(
        operation_id="users_password_reset_request", tags=["Authentication"],
        summary='Yêu cầu liên kết đặt lại mật khẩu', auth=[], request=PasswordResetRequestSerializer,
        description='Nhập email để nhận liên kết khôi phục mật khẩu. Phản hồi không tiết lộ email đã đăng ký hay chưa.',
        responses={200: PasswordResetResponseSerializer, 400: RESET_BAD_REQUEST, 429: DetailSerializer},
    )
    def post(self, request):
        serializer = PasswordResetRequestSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        link = request_password_reset(**serializer.validated_data)
        data = {"detail": "If the email belongs to an eligible account, password reset instructions will be sent."}
        if settings.DEBUG and settings.PASSWORD_RESET_PREVIEW and link:
            data["reset_url"] = link
        return Response(data)


@method_decorator(never_cache, name="dispatch")
class PasswordResetConfirmView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]
    throttle_classes = [PasswordResetConfirmThrottle]

    @extend_schema(
        operation_id="users_password_reset_confirm", tags=["Authentication"],
        summary='Đặt mật khẩu mới bằng liên kết khôi phục', auth=[], request=PasswordResetConfirmSerializer,
        description='Gửi uid, token và mật khẩu mới đã xác nhận. Liên kết chỉ dùng một lần; đổi thành công cần đăng nhập lại.',
        responses={200: DetailSerializer, 400: RESET_BAD_REQUEST, 429: DetailSerializer},
    )
    def post(self, request):
        serializer = PasswordResetConfirmSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            confirm_password_reset(**serializer.validated_data)
        except DjangoValidationError as error:
            raise ValidationError(error.message_dict) from error
        response = Response({"detail": "Password reset successfully. Please sign in again."})
        clear_refresh_cookie(response)
        return response


@method_decorator(never_cache, name="dispatch")
class LoginView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="users_login", tags=["Authentication"], summary='Đăng nhập bằng tên tài khoản và mật khẩu',
        description='Xác thực tên tài khoản và mật khẩu; trả thông tin người dùng, mã truy cập JWT và lưu mã làm mới trong cookie HttpOnly.',
        request=LoginSerializer, auth=[],
        responses={
            200: LoginResponseSerializer, 400: LOGIN_BAD_REQUEST, 403: FORBIDDEN,
            401: OpenApiResponse(DetailSerializer, description="Tên tài khoản/mật khẩu không đúng hoặc tài khoản không khả dụng."),
        },
    )
    def post(self, request):
        enforce_csrf_and_origin(request)
        ip = client_ip(request)
        ip_ok, ip_retry = check_and_increment(
            "login_ip", ip,
            limit=int(getattr(settings, "LOGIN_MAX_ATTEMPTS_PER_IP", 30)),
            window_seconds=int(getattr(settings, "LOGIN_IP_WINDOW_SECONDS", 60)),
        )
        if not ip_ok:
            response = Response(
                {"detail": "Too many login attempts. Please wait and try again."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
            response["Retry-After"] = str(ip_retry)
            return response

        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        account_key = serializer.validated_data["username"].strip().lower()
        account_limit = int(getattr(settings, "LOGIN_MAX_ATTEMPTS_PER_ACCOUNT", 10))
        account_window = int(getattr(settings, "LOGIN_ACCOUNT_WINDOW_SECONDS", 900))
        account_ok, account_retry = check_counter(
            "login_account", account_key, limit=account_limit, window_seconds=account_window,
        )
        if not account_ok:
            response = Response(
                {"detail": "Too many failed login attempts for this account. Please wait and try again."},
                status=status.HTTP_429_TOO_MANY_REQUESTS,
            )
            response["Retry-After"] = str(account_retry)
            return response

        user = authenticate_user(**serializer.validated_data)
        if user is None:
            check_and_increment(
                "login_account", account_key, limit=account_limit, window_seconds=account_window,
            )
            return Response(
                {"detail": "Invalid credentials or account unavailable."},
                status=status.HTTP_401_UNAUTHORIZED,
            )
        clear_counter("login_account", account_key)
        user.last_login = timezone.now()
        user.save(update_fields=["last_login"])
        refresh = issue_refresh_token(user)
        rotate_token(request._request)
        response = Response({"user": UserSerializer(user).data, "access": str(refresh.access_token)})
        set_refresh_cookie(response, refresh)
        return response


@method_decorator(never_cache, name="dispatch")
class TokenRefreshView(APIView):
    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="users_token_refresh", tags=["Authentication"],
        summary='Làm mới access token', request=None, auth=[],
        description='Dùng cookie phiên đăng nhập để cấp mã truy cập mới. Không gửi nội dung yêu cầu; phiên hết hạn cần đăng nhập lại.',
        responses={200: TokenRefreshResponseSerializer, 401: UNAUTHORIZED, 403: FORBIDDEN},
    )
    def post(self, request):
        enforce_csrf_and_origin(request)
        refresh_value = request.COOKIES.get(settings.JWT_REFRESH_COOKIE_NAME)
        if not refresh_value:
            return refresh_unauthorized("Refresh token missing.")
        serializer = TokenRefreshSerializer(data={"refresh": refresh_value})
        try:
            incoming = RefreshToken(refresh_value)
            user = active_user_from_access(incoming.access_token)
            serializer.is_valid(raise_exception=True)
            access = AccessToken(serializer.validated_data["access"])
            active_user_from_access(access)
        except (TokenError, AuthenticationFailed):
            return refresh_unauthorized("Refresh token invalid, expired, or unavailable.")
        if incoming.get("auth_version") != user.auth_version:
            new_refresh = issue_refresh_token(user)
            response = Response({"access": str(new_refresh.access_token)})
            set_refresh_cookie(response, new_refresh)
            return response
        response = Response({"access": serializer.validated_data["access"]})
        if refresh := serializer.validated_data.get("refresh"):
            set_refresh_cookie(response, refresh)
        return response


@method_decorator(never_cache, name="dispatch")
@method_decorator(ensure_csrf_cookie, name="get")
class SessionView(APIView):
    """Restore a browser session without treating an anonymous visitor as an error."""

    authentication_classes = []
    permission_classes = [AllowAny]

    @extend_schema(
        operation_id="users_session", tags=["Authentication"],
        summary='Khôi phục phiên đăng nhập trên trình duyệt', request=None, auth=[],
        description='Kiểm tra cookie khi mở ứng dụng. Trả trạng thái đăng nhập; nếu phiên hợp lệ, trả thêm người dùng và mã truy cập.',
        responses={200: SessionResponseSerializer},
    )
    def get(self, request):
        refresh_value = request.COOKIES.get(settings.JWT_REFRESH_COOKIE_NAME)
        if not refresh_value:
            return Response({"authenticated": False})
        try:
            refresh = RefreshToken(refresh_value)
            access = refresh.access_token
            user = active_user_from_access(access)
            access["auth_version"] = user.auth_version
        except (TokenError, AuthenticationFailed):
            response = Response({"authenticated": False})
            clear_refresh_cookie(response)
            return response
        return Response({
            "authenticated": True,
            "user": UserSerializer(user).data,
            "access": str(access),
        })


@method_decorator(never_cache, name="dispatch")
class LogoutView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="users_logout", tags=["Authentication"], summary='Đăng xuất và thu hồi refresh token',
        description='Thu hồi mã làm mới và xóa cookie phiên. Yêu cầu đăng nhập; mã truy cập đã cấp có thể còn hiệu lực đến khi hết hạn.',
        request=None, responses={204: None, 401: UNAUTHORIZED, 403: FORBIDDEN},
    )
    def post(self, request):
        enforce_csrf_and_origin(request)
        refresh_value = request.COOKIES.get(settings.JWT_REFRESH_COOKIE_NAME)
        if refresh_value:
            try:
                RefreshToken(refresh_value).blacklist()
            except TokenError:
                pass
        response = Response(status=status.HTTP_204_NO_CONTENT)
        from django.db import transaction
        from asgiref.sync import async_to_sync
        from channels.layers import get_channel_layer
        import logging
        def close_sockets():
            try:
                async_to_sync(get_channel_layer().group_send)(f'notifications.{request.user.pk}', {'type': 'session.close'})
            except Exception:
                logging.getLogger(__name__).warning('Không thể đóng socket; phiên realtime sẽ tự hết hạn.')
        transaction.on_commit(close_sockets)
        clear_refresh_cookie(response)
        return response


@method_decorator(never_cache, name="dispatch")
class MeView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(
        operation_id="users_me", tags=["Authentication"], summary='Xem thông tin tài khoản hiện tại',
        description='Trả thông tin và hồ sơ theo vai trò của tài khoản đăng nhập. Không trả mật khẩu hoặc thông tin người dùng khác.',
        responses={200: CurrentUserSerializer, 401: UNAUTHORIZED, 403: FORBIDDEN},
    )
    def get(self, request):
        return Response({"user": UserSerializer(request.user).data})

    @extend_schema(
        operation_id="users_update_me", tags=["Authentication"], summary='Cập nhật tài khoản và hồ sơ theo vai trò',
        description='Cập nhật thông tin cá nhân hoặc hồ sơ của mình. Đổi email/mật khẩu cần mật khẩu hiện tại; không được sửa vai trò hay quyền.',
        request=UserUpdateSerializer,
        responses={200: UserUpdateResponseSerializer, 400: USER_UPDATE_BAD_REQUEST, 401: UNAUTHORIZED, 403: FORBIDDEN},
    )
    def patch(self, request):
        try:
            user, password_changed = update_user_profile(actor=request.user, changes=request.data)
        except DjangoValidationError as error:
            raise ValidationError(error.message_dict) from error
        except IntegrityError as error:
            # Validation and the unique database constraint both protect concurrent requests.
            duplicate = {}
            if isinstance(request.data, dict):
                for field in ("username", "email"):
                    value = request.data.get(field)
                    if isinstance(value, str) and User.objects.filter(**{f"{field}__iexact": value.strip()}).exclude(pk=request.user.pk).exists():
                        duplicate[field] = [f"This {field} is already registered."]
            if duplicate:
                raise ValidationError(duplicate) from error
            raise
        response = Response({"user": UserSerializer(user).data, "requires_login": password_changed})
        if password_changed:
            clear_refresh_cookie(response)
        return response


@method_decorator(never_cache, name="dispatch")
class AvatarUploadView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser]

    @extend_schema(
        operation_id="users_upload_avatar", tags=["Authentication"], summary='Tải ảnh đại diện từ máy lên',
        description='Tải ảnh JPG, PNG hoặc WebP qua trường avatar, tối đa 5 MB và 4096 pixel mỗi chiều. Thay ảnh đại diện của tài khoản đăng nhập.',
        request=AvatarUploadSerializer,
        responses={200: CurrentUserSerializer, 400: AVATAR_BAD_REQUEST, 401: UNAUTHORIZED, 403: FORBIDDEN, 415: DetailSerializer},
    )
    def post(self, request):
        serializer = AvatarUploadSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            user = upload_avatar(actor=request.user, upload=serializer.validated_data["avatar"], absolute_url=request.build_absolute_uri)
        except DjangoValidationError as error:
            raise ValidationError(error.message_dict) from error
        return Response({"user": UserSerializer(user).data})
