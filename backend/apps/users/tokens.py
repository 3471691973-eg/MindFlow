from django.contrib.auth import get_user_model
from rest_framework.exceptions import AuthenticationFailed
from rest_framework_simplejwt.serializers import TokenRefreshSerializer
from rest_framework_simplejwt.tokens import RefreshToken


class ActiveUserTokenRefreshSerializer(TokenRefreshSerializer):
    """Validate the user before rotating a refresh token."""

    def validate(self, attrs):
        refresh = RefreshToken(attrs["refresh"])
        user_id = refresh.payload.get("user_id")
        user = get_user_model().objects.filter(pk=user_id).first()
        if user is None or not user.is_active or user.deleted_at is not None:
            raise AuthenticationFailed("用户已停用或注销")
        return super().validate(attrs)
