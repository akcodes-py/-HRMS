from django.urls import path

from .system_views import EmailLogListView, TestEmailView
from .views import N8nWebhookView

urlpatterns = [
    path("integrations/n8n/", N8nWebhookView.as_view(), name="n8n-webhook"),
    path("system/email-logs/", EmailLogListView.as_view(), name="system-email-logs"),
    path("system/test-email/", TestEmailView.as_view(), name="system-test-email"),
]
