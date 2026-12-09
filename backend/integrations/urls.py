from django.urls import path

from .views import N8nWebhookView

urlpatterns = [
    path("integrations/n8n/", N8nWebhookView.as_view(), name="n8n-webhook"),
]
