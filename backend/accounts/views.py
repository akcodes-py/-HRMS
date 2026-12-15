from django.contrib.auth import get_user_model
from rest_framework import serializers, status, viewsets
from rest_framework.decorators import action
from rest_framework.permissions import AllowAny, IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView
from rest_framework_simplejwt.exceptions import TokenError
from rest_framework_simplejwt.tokens import RefreshToken
from rest_framework_simplejwt.views import TokenObtainPairView

from audits.utils import log_action
from config.permissions import IsAdmin
from integrations.n8n import emit_event

from .serializers import (
    ChangePasswordSerializer,
    HRMSTokenObtainPairSerializer,
    RegisterSerializer,
    UserSerializer,
)

User = get_user_model()


class LoginView(TokenObtainPairView):
    permission_classes = [AllowAny]
    serializer_class = HRMSTokenObtainPairSerializer

    def post(self, request, *args, **kwargs):
        response = super().post(request, *args, **kwargs)
        if response.status_code == 200:
            actor = User.objects.filter(email=(request.data.get("email") or "").lower()).first()
            log_action(
                request,
                action="AUTH_LOGIN",
                model_name="User",
                object_id=response.data.get("user", {}).get("id"),
                description=f"{actor.full_name if actor else request.data.get('email')} signed in",
                user=actor,
                audit_status="ALLOWED",
                metadata={"source": "auth_login"},
            )
        return response


class LogoutSerializer(serializers.Serializer):
    refresh = serializers.CharField(required=False, allow_blank=True)


class LogoutView(APIView):
    """Blacklist the refresh token so it cannot be reused after logout."""

    permission_classes = [IsAuthenticated]
    serializer_class = LogoutSerializer

    def post(self, request):
        refresh = request.data.get("refresh")
        if refresh:
            try:
                RefreshToken(refresh).blacklist()
            except TokenError:
                pass  # already invalid/rotated; logout still succeeds
        log_action(
            request,
            action="LOGOUT",
            model_name="User",
            object_id=request.user.pk,
            description=f"User {request.user.email} signed out",
        )
        return Response(status=status.HTTP_205_RESET_CONTENT)


class RegisterView(APIView):
    permission_classes = [AllowAny]
    serializer_class = RegisterSerializer

    def post(self, request):
        serializer = RegisterSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        user = serializer.save()
        log_action(
            request,
            action="CREATE",
            model_name="User",
            object_id=user.pk,
            description=f"Self registration for {user.email}",
        )
        emit_event("user.registered", {"user_id": user.pk, "email": user.email, "role": user.role})
        return Response(UserSerializer(user).data, status=status.HTTP_201_CREATED)


class MeView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = UserSerializer

    def get(self, request):
        return Response(UserSerializer(request.user).data)

    def patch(self, request):
        serializer = UserSerializer(request.user, data=request.data, partial=True)
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response(serializer.data)


class ChangePasswordView(APIView):
    permission_classes = [IsAuthenticated]
    serializer_class = ChangePasswordSerializer

    def post(self, request):
        serializer = ChangePasswordSerializer(data=request.data, context={"request": request})
        serializer.is_valid(raise_exception=True)
        serializer.save()
        return Response({"detail": "Password updated successfully."})


class UserViewSet(viewsets.ModelViewSet):
    queryset = User.objects.all()
    serializer_class = UserSerializer
    permission_classes = [IsAdmin]
    search_fields = ["username", "email", "first_name", "last_name"]
    filterset_fields = ["role", "is_active"]
    ordering_fields = ["date_joined", "username", "role"]

    def perform_destroy(self, instance):
        instance.is_active = False
        instance.save(update_fields=["is_active"])

    @action(detail=True, methods=["post"], permission_classes=[IsAdmin])
    def toggle_active(self, request, pk=None):
        user = self.get_object()
        user.is_active = not user.is_active
        user.save(update_fields=["is_active"])
        return Response(UserSerializer(user).data)

    @action(detail=False, methods=["get"])
    def stats(self, request):
        data = {
            "total": User.objects.count(),
            "active": User.objects.filter(is_active=True).count(),
            "by_role": {
                role: User.objects.filter(role=role).count()
                for role, _ in User.Role.choices
            },
        }
        return Response(data)


class RequestOTPSerializer(serializers.Serializer):
    email = serializers.EmailField()


class VerifyOTPSerializer(serializers.Serializer):
    email = serializers.EmailField()
    otp = serializers.CharField(max_length = 6, min_length = 6)


class ResetPasswordSerializer(serializers.Serializer):
    email = serializers.EmailField()
    reset_token = serializers.CharField()
    new_password = serializers.CharField(min_length = 8, write_only = True)


class RequestOTPView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = "forgot_password"

    def post(self, request):
        from .otp import request_otp

        serializer = RequestOTPSerializer(data = request.data)
        serializer.is_valid(raise_exception = True)
        request_otp(serializer.validated_data["email"], request = request)
        return Response(
            {"detail": "If an account exists for this email, a reset code has been sent."}
        )


class VerifyOTPView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = "forgot_password"

    def post(self, request):
        from .otp import verify_otp

        serializer = VerifyOTPSerializer(data = request.data)
        serializer.is_valid(raise_exception = True)
        token, error = verify_otp(
            serializer.validated_data["email"],
            serializer.validated_data["otp"],
            request = request,
        )
        if token is None:
            return Response({"detail": error}, status = status.HTTP_400_BAD_REQUEST)
        return Response({"reset_token": token})


class ResetPasswordView(APIView):
    permission_classes = [AllowAny]
    throttle_scope = "forgot_password"

    def post(self, request):
        from django.contrib.auth.password_validation import validate_password

        from .otp import reset_password

        serializer = ResetPasswordSerializer(data = request.data)
        serializer.is_valid(raise_exception = True)
        try:
            validate_password(serializer.validated_data["new_password"])
        except Exception as exc:
            return Response(
                {"detail": " ".join(exc.messages) if hasattr(exc, "messages") else str(exc)},
                status = status.HTTP_400_BAD_REQUEST,
            )
        ok, error = reset_password(
            serializer.validated_data["email"],
            serializer.validated_data["reset_token"],
            serializer.validated_data["new_password"],
            request = request,
        )
        if not ok:
            return Response({"detail": error}, status = status.HTTP_400_BAD_REQUEST)
        return Response({"detail": "Password updated. Please sign in with your new password."})
