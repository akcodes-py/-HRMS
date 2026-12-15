from django.urls import include, path
from rest_framework.routers import DefaultRouter
from rest_framework_simplejwt.views import TokenRefreshView

from .views import (
    ChangePasswordView,
    LoginView,
    LogoutView,
    MeView,
    RegisterView,
    RequestOTPView,
    ResetPasswordView,
    UserViewSet,
    VerifyOTPView,
)

router = DefaultRouter()
router.register("users", UserViewSet, basename="user")

urlpatterns = [
    path("auth/login/", LoginView.as_view(), name="login"),
    path("auth/refresh/", TokenRefreshView.as_view(), name="token-refresh"),
    path("auth/logout/", LogoutView.as_view(), name="logout"),
    path("auth/register/", RegisterView.as_view(), name="register"),
    path("auth/me/", MeView.as_view(), name="me"),
    path("auth/change-password/", ChangePasswordView.as_view(), name="change-password"),
    path(
        "auth/forgot-password/request-otp/",
        RequestOTPView.as_view(),
        name="forgot-password-request-otp",
    ),
    path(
        "auth/forgot-password/verify-otp/",
        VerifyOTPView.as_view(),
        name="forgot-password-verify-otp",
    ),
    path(
        "auth/forgot-password/reset-password/",
        ResetPasswordView.as_view(),
        name="forgot-password-reset",
    ),
    path("", include(router.urls)),
]
