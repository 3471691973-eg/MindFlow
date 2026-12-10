from django.conf import settings
from django.contrib.auth import authenticate
from django.utils import timezone
from drf_spectacular.types import OpenApiTypes
from drf_spectacular.utils import extend_schema, extend_schema_view
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.throttling import ScopedRateThrottle
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken

from apps.common import error_codes
from apps.common.exceptions import AppError
from apps.users.tokens import ActiveUserTokenRefreshSerializer

from .serializers import (
    AuthResponseSerializer,
    LoginSerializer,
    LogoutSerializer,
    RefreshRequestSerializer,
    RegisterSerializer,
    TokenPairSerializer,
    UserSerializer,
)


def _token_payload(user) -> dict:
    refresh = RefreshToken.for_user(user)
    access_lifetime = int(settings.SIMPLE_JWT["ACCESS_TOKEN_LIFETIME"].total_seconds())
    return {
        "access": str(refresh.access_token),
        "refresh": str(refresh),
        "token_type": "Bearer",
        "expires_in": access_lifetime,
    }


@extend_schema_view(post=extend_schema(request=RegisterSerializer, responses={201: AuthResponseSerializer}, operation_id="auth_register"))
class RegisterView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth_register"

    @extend_schema(
        request=RegisterSerializer,
        responses={201: AuthResponseSerializer},
        operation_id="auth_register",
    )
    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        body = {
            "user": UserSerializer(user).data,
            **_token_payload(user),
        }
        return Response(body, status=201)


@extend_schema_view(post=extend_schema(request=LoginSerializer, responses={200: AuthResponseSerializer}, operation_id="auth_login"))
class LoginView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth_login"

    @extend_schema(
        request=LoginSerializer,
        responses={200: AuthResponseSerializer},
        operation_id="auth_login",
    )
    def post(self, request):
        serializer = LoginSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        username = serializer.validated_data["username"].strip().lower()
        user = authenticate(
            request=request,
            username=username,
            password=serializer.validated_data["password"],
        )
        if user is None or not user.is_active or user.deleted_at is not None:
            raise AppError(
                code=error_codes.AUTH_INVALID_CREDENTIALS,
                message="用户名或密码错误",
                status=401,
            )
        user.last_login = timezone.now()
        user.save(update_fields=["last_login"])
        return Response(
            {
                "user": UserSerializer(user).data,
                **_token_payload(user),
            }
        )


@extend_schema_view(post=extend_schema(request=RefreshRequestSerializer, responses={200: TokenPairSerializer}, operation_id="auth_token_refresh"))
class TokenRefreshView(APIView):
    permission_classes = [AllowAny]
    throttle_classes = [ScopedRateThrottle]
    throttle_scope = "auth_refresh"

    @extend_schema(
        request=RefreshRequestSerializer,
        responses={200: TokenPairSerializer},
        operation_id="auth_token_refresh",
    )
    def post(self, request):
        serializer = ActiveUserTokenRefreshSerializer(data=request.data)
        try:
            serializer.is_valid(raise_exception=True)
        except TokenError as exc:
            raise AppError(
                code=error_codes.AUTH_TOKEN_INVALID,
                message="Refresh Token 无效或已失效",
                status=401,
            ) from exc
        data = dict(serializer.validated_data)
        data.setdefault("token_type", "Bearer")
        data["expires_in"] = int(
            settings.SIMPLE_JWT["ACCESS_TOKEN_LIFETIME"].total_seconds()
        )
        return Response(data)


@extend_schema_view(post=extend_schema(request=LogoutSerializer, responses={204: None}, operation_id="auth_logout"))
class LogoutView(APIView):
    permission_classes = [AllowAny]

    @extend_schema(
        request=LogoutSerializer,
        responses={204: None},
        operation_id="auth_logout",
    )
    def post(self, request):
        serializer = LogoutSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            RefreshToken(serializer.validated_data["refresh"]).blacklist()
        except TokenError:
            # Logout is idempotent and must not reveal token validity.
            pass
        return Response(status=204)


@extend_schema_view(get=extend_schema(responses={200: UserSerializer}, operation_id="auth_me"))
class MeView(APIView):
    permission_classes = [IsAuthenticated]

    @extend_schema(responses={200: UserSerializer}, operation_id="auth_me")
    def get(self, request):
        return Response(UserSerializer(request.user).data)
