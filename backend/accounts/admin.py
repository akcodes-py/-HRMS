from django.contrib import admin
from django.contrib.auth.admin import UserAdmin as DjangoUserAdmin

from .models import User


@admin.register(User)
class UserAdmin(DjangoUserAdmin):
    list_display = ("email", "username", "full_name", "role", "is_active", "is_staff")
    list_filter = ("role", "is_active", "is_staff")
    search_fields = ("email", "username", "first_name", "last_name")
    ordering = ("email",)

    fieldsets = DjangoUserAdmin.fieldsets + (
        (
            "HRMS profile",
            {
                "fields": (
                    "role",
                    "phone",
                    "address",
                    "city",
                    "state",
                    "zip_code",
                    "country",
                    "avatar",
                )
            },
        ),
    )
    add_fieldsets = DjangoUserAdmin.add_fieldsets + (
        ("HRMS profile", {"fields": ("email", "first_name", "last_name", "role")}),
    )
