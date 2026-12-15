from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import ChatView, ConversationViewSet, PendingActionView, StatusView

router = DefaultRouter()
router.register("conversations", ConversationViewSet, basename="ai-conversation")

urlpatterns = [
    path("assistant/chat/", ChatView.as_view(), name="natt-ai-chat"),
    path("assistant/status/", StatusView.as_view(), name="natt-ai-status"),
    path(
        "assistant/pending-actions/<int:pk>/<str:action>/",
        PendingActionView.as_view(),
        name="natt-ai-pending-action",
    ),
    path("assistant/", include(router.urls)),
]
