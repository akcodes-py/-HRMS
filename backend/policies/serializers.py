from rest_framework import serializers

from .models import PolicyDocument


class PolicyDocumentSerializer(serializers.ModelSerializer):
    chunk_count = serializers.SerializerMethodField()

    class Meta:
        model = PolicyDocument
        fields = ["id", "tenant", "title", "filename", "allowed_roles", "uploaded_at", "chunk_count"]

    def get_chunk_count(self, obj):
        return obj.chunks.count()
