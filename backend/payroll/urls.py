from django.urls import include, path
from rest_framework.routers import DefaultRouter

from .views import PayrollRunViewSet, PayslipViewSet, SalaryStructureViewSet

router = DefaultRouter()
router.register("payroll-runs", PayrollRunViewSet, basename="payroll-run")
router.register("payslips", PayslipViewSet, basename="payslip")
router.register("salary-structures", SalaryStructureViewSet, basename="salary-structure")

urlpatterns = [path("", include(router.urls))]
