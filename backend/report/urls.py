from django.urls import path

from .views import (
    AttendanceTrendView,
    DashboardView,
    DepartmentCostView,
    HeadcountView,
    PayrollTrendView,
)

urlpatterns = [
    path("reports/dashboard/", DashboardView.as_view(), name="dashboard"),
    path("reports/attendance-trend/", AttendanceTrendView.as_view(), name="attendance-trend"),
    path("reports/headcount/", HeadcountView.as_view(), name="headcount"),
    path("reports/payroll-trend/", PayrollTrendView.as_view(), name="payroll-trend"),
    path("reports/department-cost/", DepartmentCostView.as_view(), name="department-cost"),
]
