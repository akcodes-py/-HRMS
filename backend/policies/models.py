from django.db import models


class PolicyDocument(models.Model):
    tenant = models.ForeignKey(
        "tenancy.Organization",
        on_delete = models.CASCADE,
        related_name = "policy_documents",
        null = True,
        blank = True,
    )
    title = models.CharField(max_length = 200)
    filename = models.CharField(max_length = 255, blank = True)
    allowed_roles = models.JSONField(default = list, blank = True)
    uploaded_at = models.DateTimeField(auto_now_add = True)

    class Meta:
        ordering = ["-uploaded_at"]

    def __str__(self):
        return self.title


class PolicyChunk(models.Model):
    tenant = models.ForeignKey(
        "tenancy.Organization",
        on_delete = models.CASCADE,
        related_name = "policy_chunks",
        null = True,
        blank = True,
    )
    document = models.ForeignKey(
        PolicyDocument,
        on_delete = models.CASCADE,
        related_name = "chunks",
    )
    section = models.CharField(max_length = 200, blank = True)
    content = models.TextField()
    embedding = models.JSONField(default = list, blank = True)
    allowed_roles = models.JSONField(default = list, blank = True)
    created_at = models.DateTimeField(auto_now_add = True)

    class Meta:
        ordering = ["document_id", "id"]
        indexes = [models.Index(fields = ["tenant", "document"])]

    def __str__(self):
        return f"{self.document.title} :: {self.section or self.pk}"
