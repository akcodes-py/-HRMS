from django.db import models


class EmployeeFeedback(models.Model):
    tenant = models.ForeignKey(
        "tenancy.Organization",
        on_delete=models.SET_NULL,
        null=True,
        blank=True,
        related_name="employee_feedback",
    )
    sentiment = models.CharField(max_length=20, default="NEUTRAL")
    category = models.CharField(max_length=60, blank=True)
    content = models.TextField()
    created_at = models.DateTimeField(auto_now_add=True, db_index=True)

    class Meta:
        ordering = ["-created_at"]

    def __str__(self):
        return f"{self.sentiment} · {self.category or 'general'}"
