from django.conf import settings
from django.db import models


class AuditLog(models.Model):
    class Action(models.TextChoices):
        LOGIN = "LOGIN", "Login"
        LOGOUT = "LOGOUT", "Logout"
        CREATE = "CREATE", "Create"
        UPDATE = "UPDATE", "Update"
        DELETE = "DELETE", "Delete"
        APPROVE = "APPROVE", "Approve"
        REJECT = "REJECT", "Reject"
        GENERATE = "GENERATE", "Generate"
        OTHER = "OTHER", "Other"
        AUTH_LOGIN = "AUTH_LOGIN", "Auth login"
        POLICY_QUERY = "POLICY_QUERY", "Policy query"
        ACTION_PROPOSED = "ACTION_PROPOSED", "Action proposed"
        ACTION_CONFIRMED = "ACTION_CONFIRMED", "Action confirmed"
        SLOT_BOOKED = "SLOT_BOOKED", "Slot booked"
        SLOT_CANCELLED = "SLOT_CANCELLED", "Slot cancelled"
        RESUME_SCREENED = "RESUME_SCREENED", "Resume screened"
        POLICY_UPLOADED = "POLICY_UPLOADED", "Policy uploaded"
        RBAC_BLOCKED = "RBAC_BLOCKED", "RBAC blocked"
        INJECTION_BLOCKED = "INJECTION_BLOCKED", "Injection blocked"
        AI_TOOL_CALL = "AI_TOOL_CALL", "AI tool call"

    class Status(models.TextChoices):
        ALLOWED = "ALLOWED", "Allowed"
        BLOCKED = "BLOCKED", "Blocked"
        INJECTION_BLOCKED = "INJECTION_BLOCKED", "Injection blocked"
        ACTION_EXECUTED = "ACTION_EXECUTED", "Action executed"

    tenant = models.ForeignKey(
        "tenancy.Organization",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_logs",
    )
    user = models.ForeignKey(
        settings.AUTH_USER_MODEL,
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="audit_logs",
    )
    role = models.CharField(max_length=20, blank=True)
    tool_name = models.CharField(max_length=80, blank=True)
    status = models.CharField(
        max_length=20, choices=Status.choices, default=Status.ALLOWED, db_index=True
    )
    reason = models.CharField(max_length=300, blank=True)
    action = models.CharField(max_length=20, choices=Action.choices, default=Action.OTHER)
    model_name = models.CharField(max_length=100, blank=True)
    object_id = models.CharField(max_length=50, blank=True)
    description = models.TextField(blank=True)
    path = models.CharField(max_length=255, blank=True)
    method = models.CharField(max_length=10, blank=True)
    status_code = models.PositiveSmallIntegerField(null=True, blank=True)
    ip_address = models.GenericIPAddressField(null=True, blank=True)
    user_agent = models.CharField(max_length=300, blank=True)
    metadata = models.JSONField(default=dict, blank=True)
    request_id = models.CharField(max_length=64, blank=True, db_index=True)
    sequence_no = models.PositiveIntegerField(null=True, blank=True)
    prev_hash = models.CharField(max_length=64, blank=True)
    row_hash = models.CharField(max_length=64, blank=True, db_index=True)
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]
        verbose_name = "Audit log"
        verbose_name_plural = "Audit logs"
        constraints = [
            models.UniqueConstraint(
                fields=["tenant", "sequence_no"],
                name="uniq_audit_tenant_sequence",
            )
        ]

    def __str__(self):
        actor = self.user.full_name if self.user else "Anonymous"
        return f"{actor} {self.action} {self.model_name} @ {self.created_at:%Y-%m-%d %H:%M}"
