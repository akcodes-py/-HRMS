from rest_framework import serializers

from .models import CandidateScreening, JobApplication, JobPosting


class JobPostingSerializer(serializers.ModelSerializer):
    department_name = serializers.CharField(source="department.name", read_only=True, default="")
    applications_count = serializers.IntegerField(read_only=True)
    status_display = serializers.CharField(source="get_status_display", read_only=True)
    posted_by_name = serializers.SerializerMethodField()

    class Meta:
        model = JobPosting
        fields = [
            "id",
            "title",
            "department",
            "department_name",
            "description",
            "responsibilities",
            "requirements",
            "location",
            "is_remote",
            "employment_type",
            "experience_min",
            "experience_max",
            "salary_min",
            "salary_max",
            "openings",
            "status",
            "status_display",
            "closing_date",
            "posted_by",
            "posted_by_name",
            "applications_count",
            "created_at",
            "updated_at",
        ]
        read_only_fields = ["posted_by", "created_at", "updated_at"]

    def get_posted_by_name(self, obj):
        return obj.posted_by.full_name if obj.posted_by else None

    def validate(self, attrs):
        salary_min = attrs.get("salary_min", getattr(self.instance, "salary_min", 0))
        salary_max = attrs.get("salary_max", getattr(self.instance, "salary_max", 0))
        if salary_max and salary_min and salary_max < salary_min:
            raise serializers.ValidationError(
                {"salary_max": "Maximum salary must be greater than the minimum."}
            )
        exp_min = attrs.get("experience_min", getattr(self.instance, "experience_min", 0))
        exp_max = attrs.get("experience_max", getattr(self.instance, "experience_max", 0))
        if exp_max and exp_max < exp_min:
            raise serializers.ValidationError(
                {"experience_max": "Maximum experience must be greater than the minimum."}
            )
        return attrs


class JobApplicationSerializer(serializers.ModelSerializer):
    job_title = serializers.CharField(source="job.title", read_only=True)
    stage_display = serializers.CharField(source="get_stage_display", read_only=True)

    class Meta:
        model = JobApplication
        fields = [
            "id",
            "job",
            "job_title",
            "candidate_name",
            "email",
            "phone",
            "resume_url",
            "source",
            "stage",
            "stage_display",
            "rating",
            "interview_date",
            "notes",
            "applied_at",
            "updated_at",
        ]
        read_only_fields = ["applied_at", "updated_at"]

    def validate_rating(self, value):
        if not 0 <= value <= 5:
            raise serializers.ValidationError("Rating must be between 0 and 5.")
        return value


class CandidateScreeningSerializer(serializers.ModelSerializer):
    class Meta:
        model = CandidateScreening
        fields = [
            "id",
            "tenant",
            "job",
            "candidate_name",
            "fit_score",
            "matched_skills",
            "missing_skills",
            "evidence_quotes",
            "interview_questions",
            "recommendation",
            "created_at",
        ]
        read_only_fields = fields


class StageMoveSerializer(serializers.Serializer):
    stage = serializers.ChoiceField(choices=JobApplication.Stage.choices)
    notes = serializers.CharField(required=False, allow_blank=True)
