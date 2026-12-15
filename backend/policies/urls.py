from django.urls import path

from .views import PolicyDocumentDetailView, PolicyDocumentListView, PolicyUploadView

urlpatterns = [
    path("policies/upload/", PolicyUploadView.as_view(), name = "policy-upload"),
    path("policies/", PolicyDocumentListView.as_view(), name = "policy-list"),
    path("policies/<int:pk>/", PolicyDocumentDetailView.as_view(), name = "policy-detail"),
]
