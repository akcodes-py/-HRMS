import os
import re

from io import BytesIO

from rest_framework import status
from rest_framework.parsers import FormParser, JSONParser, MultiPartParser
from rest_framework.permissions import IsAuthenticated
from rest_framework.response import Response
from rest_framework.views import APIView

from audits.models import AuditLog
from audits.utils import record_audit_event
from tenancy.utils import get_tenant

from .models import PolicyDocument
from .serializers import PolicyDocumentSerializer
from .services import chunk_text, embed, invalidate_index

MAX_POLICY_BYTES = 5 * 1024 * 1024
SAFE_FILENAME = re.compile(r"[^A-Za-z0-9._-]+")


def _sanitize_filename(name):
    return SAFE_FILENAME.sub("_", os.path.basename(name or ""))[:200]


def _extract_text(upload):
    raw = upload.read()
    if len(raw) > MAX_POLICY_BYTES:
        raise ValueError("Policy files must be 5 MB or smaller.")
    name = (getattr(upload, "name", "") or "").lower()
    if name.endswith(".pdf"):
        if not raw.startswith(b"%PDF-"):
            raise ValueError("That file is not a valid PDF (magic bytes missing).")
        try:
            from pypdf import PdfReader

            reader = PdfReader(BytesIO(raw))
            if reader.is_encrypted:
                raise ValueError("Encrypted PDFs are not supported.")
            return "\n".join((page.extract_text() or "") for page in reader.pages)
        except ValueError:
            raise
        except Exception:
            return ""
    if b"\x00" in raw:
        raise ValueError("Markdown and text files must not contain null bytes.")
    try:
        return raw.decode("utf-8")
    except UnicodeDecodeError:
        raise ValueError("Markdown and text files must be valid UTF-8.")


class PolicyUploadView(APIView):
    permission_classes = [IsAuthenticated]
    parser_classes = [MultiPartParser, FormParser, JSONParser]

    def post(self, request):
        if request.user.role not in ("HR", "ADMIN") and not request.user.is_admin:
            return Response(
                {"detail": "Only HR and Admin can upload policy documents."},
                status = status.HTTP_403_FORBIDDEN,
            )
        tenant = get_tenant(request = request)
        title = (request.data.get("title") or "").strip()
        allowed_roles = request.data.get("allowed_roles") or []
        if isinstance(allowed_roles, str):
            allowed_roles = [role.strip() for role in allowed_roles.split(",") if role.strip()]
        text = (request.data.get("content") or "").strip()
        filename = ""
        upload = request.FILES.get("file")
        if upload is not None:
            if upload.size > MAX_POLICY_BYTES:
                return Response(
                    {"detail": "Policy files must be 5 MB or smaller."},
                    status = status.HTTP_400_BAD_REQUEST,
                )
            filename = _sanitize_filename(upload.name)
            try:
                text = _extract_text(upload).strip()
            except ValueError as exc:
                return Response(
                    {"detail": str(exc)}, status = status.HTTP_400_BAD_REQUEST
                )
        if not title:
            title = filename or "Untitled policy"
        if not text:
            return Response(
                {"detail": "No readable text found. Upload a PDF, Markdown or text file, or paste content."},
                status = status.HTTP_400_BAD_REQUEST,
            )
        document = PolicyDocument.objects.create(
            tenant = tenant,
            title = title[:200],
            filename = filename,
            allowed_roles = allowed_roles,
        )
        created = 0
        for section, content in chunk_text(text):
            document.chunks.create(
                tenant = tenant,
                section = section,
                content = content,
                embedding = embed(content),
                allowed_roles = allowed_roles,
            )
            created += 1
        invalidate_index(getattr(tenant, "pk", None))
        record_audit_event(
            tenant = tenant,
            actor = request.user,
            action = AuditLog.Action.POLICY_UPLOADED,
            status = AuditLog.Status.ALLOWED,
            summary = f"Uploaded policy document {document.title}",
            tool_name = "policy_upload",
            model_name = "PolicyDocument",
            object_id = document.pk,
            request = request,
            metadata = {"chunks": created, "filename": filename},
        )
        return Response(
            {
                "document": PolicyDocumentSerializer(document).data,
                "chunks_created": created,
            },
            status = status.HTTP_201_CREATED,
        )


class PolicyDocumentListView(APIView):
    permission_classes = [IsAuthenticated]

    def get(self, request):
        tenant = get_tenant(request = request)
        documents = PolicyDocument.objects.filter(tenant = tenant)
        return Response(PolicyDocumentSerializer(documents, many = True).data)


class PolicyDocumentDetailView(APIView):
    permission_classes = [IsAuthenticated]

    def _document(self, request, pk):
        from config.permissions import IsHRAdmin

        if not IsHRAdmin().has_permission(request, self):
            return None, Response(
                {"detail": "Only HR and Admin can manage policy documents."},
                status = status.HTTP_403_FORBIDDEN,
            )
        tenant = get_tenant(request = request)
        document = PolicyDocument.objects.filter(pk = pk, tenant = tenant).first()
        if document is None:
            return None, Response(
                {"detail": "Policy document not found."},
                status = status.HTTP_404_NOT_FOUND,
            )
        return document, None

    def delete(self, request, pk):
        document, error = self._document(request, pk)
        if error is not None:
            return error
        tenant = document.tenant
        title = document.title
        document.delete()
        invalidate_index(getattr(tenant, "pk", None))
        record_audit_event(
            tenant = tenant,
            actor = request.user,
            action = AuditLog.Action.POLICY_UPLOADED,
            status = AuditLog.Status.ALLOWED,
            summary = f"Deleted policy document {title}",
            tool_name = "policy_delete",
            model_name = "PolicyDocument",
            object_id = pk,
            request = request,
        )
        return Response(status = status.HTTP_204_NO_CONTENT)

    def post(self, request, pk):
        document, error = self._document(request, pk)
        if error is not None:
            return error
        reindexed = 0
        for chunk in document.chunks.all():
            chunk.embedding = embed(chunk.content)
            chunk.save(update_fields = ["embedding"])
            reindexed += 1
        invalidate_index(getattr(document.tenant, "pk", None))
        return Response({"document": document.pk, "chunks_reindexed": reindexed})
