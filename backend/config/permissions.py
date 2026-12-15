"""Reusable role based permissions.

Roles are defined on ``accounts.User``.  Every viewset in the project uses one
of these classes so that the access matrix lives in a single place.
"""

from rest_framework.permissions import SAFE_METHODS, BasePermission


class IsAdmin(BasePermission):
    message = "Only administrators can perform this action."

    def has_permission(self, request, view):
        return bool(request.user and request.user.is_authenticated and request.user.is_admin)


class IsAdminOrHR(BasePermission):
    message = "Only administrators or HR staff can perform this action."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role in {"ADMIN", "HR"}
        )


class IsHRAdmin(BasePermission):
    message = "Only HR admins can perform this action."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and (request.user.role in {"ADMIN", "HR"} or request.user.is_admin)
        )


class IsManagerOrAbove(BasePermission):
    message = "Only managers or above can perform this action."

    def has_permission(self, request, view):
        return bool(
            request.user
            and request.user.is_authenticated
            and request.user.role in {"ADMIN", "HR", "MANAGER"}
        )


class IsAdminOrReadOnly(BasePermission):
    def has_permission(self, request, view):
        if request.method in SAFE_METHODS:
            return bool(request.user and request.user.is_authenticated)
        return bool(request.user and request.user.is_authenticated and request.user.is_admin)


class IsAdminOrHRorReadOnly(BasePermission):
    def has_permission(self, request, view):
        if not (request.user and request.user.is_authenticated):
            return False
        if request.method in SAFE_METHODS:
            return True
        return request.user.role in {"ADMIN", "HR"}


class IsSelfOrAdminOrHR(BasePermission):
    """Object level permission: owner, admin, or HR may access."""

    def has_object_permission(self, request, view, obj):
        user = request.user
        if user.role in {"ADMIN", "HR"}:
            return True
        owner = getattr(obj, "user", None)
        if owner is None and hasattr(obj, "employee"):
            owner = getattr(obj.employee, "user", None)
        return owner == user
