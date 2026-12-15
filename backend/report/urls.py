from django.urls import path

from .views import (
    AnalyticsOverviewView,
    AttendanceTrendView,
    DashboardView,
    DepartmentCostView,
    EvalsReportView,
    HeadcountView,
    PayrollTrendView,
)

urlpatterns = [
    path("reports/dashboard/", DashboardView.as_view(), name="dashboard"),
    path("reports/attendance-trend/", AttendanceTrendView.as_view(), name="attendance-trend"),
    path("reports/headcount/", HeadcountView.as_view(), name="headcount"),
    path("reports/payroll-trend/", PayrollTrendView.as_view(), name="payroll-trend"),
    path("reports/department-cost/", DepartmentCostView.as_view(), name="department-cost"),
    path("analytics/overview/", AnalyticsOverviewView.as_view(), name="analytics-overview"),
    path("analytics/evals/", EvalsReportView.as_view(), name="analytics-evals"),
]
