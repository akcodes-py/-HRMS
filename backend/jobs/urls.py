from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import JobApplicationViewSet, JobPostingViewSet

router = DefaultRouter()
router.register("jobs", JobPostingViewSet, basename="job")
router.register("applications", JobApplicationViewSet, basename="application")

urlpatterns = [path("", include(router.urls))]
