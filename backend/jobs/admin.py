from django.contrib import admin

from .models import JobApplication, JobPosting


class JobApplicationInline(admin.TabularInline):
    model = JobApplication
    extra = 0


@admin.register(JobPosting)
class JobPostingAdmin(admin.ModelAdmin):
    list_display = ("title", "department", "status", "openings", "applications_count", "created_at")
    list_filter = ("status", "employment_type", "department")
    search_fields = ("title", "location")
    inlines = [JobApplicationInline]


@admin.register(JobApplication)
class JobApplicationAdmin(admin.ModelAdmin):
    list_display = ("candidate_name", "job", "stage", "rating", "applied_at")
    list_filter = ("stage", "job", "source")
    search_fields = ("candidate_name", "email")
