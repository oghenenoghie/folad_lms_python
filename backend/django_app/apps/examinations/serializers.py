from rest_framework import serializers

from apps.accounts.portal import is_portal_user
from apps.academics.models import ClassSubject
from apps.core.serializers import PublicIdRelatedField
from apps.core.storage import get_presigned_download_url
from apps.schools.models import School, Term
from apps.staff.models import Teacher
from apps.students.models import Student
from apps.timetable.models import Room

from .models import (
    Assessment,
    Exam,
    ExamSchedule,
    GradeBand,
    GradingScheme,
    Invigilator,
    Question,
    QuestionOption,
    Result,
    ResultWorkflowState,
    StudentAnswer,
)


class GradingSchemeSerializer(serializers.ModelSerializer):
    school = PublicIdRelatedField(queryset=School.objects)

    class Meta:
        model = GradingScheme
        fields = ["public_id", "school", "name", "is_default"]


class GradeBandSerializer(serializers.ModelSerializer):
    grading_scheme = PublicIdRelatedField(queryset=GradingScheme.objects)

    class Meta:
        model = GradeBand
        fields = ["public_id", "grading_scheme", "grade", "min_score", "max_score", "remark"]


class ExamSerializer(serializers.ModelSerializer):
    term = PublicIdRelatedField(queryset=Term.objects)
    school = PublicIdRelatedField(read_only=True)
    academic_year = PublicIdRelatedField(read_only=True)

    class Meta:
        model = Exam
        fields = ["public_id", "school", "academic_year", "term", "name", "start_date", "end_date"]


class ExamScheduleSerializer(serializers.ModelSerializer):
    exam = PublicIdRelatedField(queryset=Exam.objects)
    class_subject = PublicIdRelatedField(queryset=ClassSubject.objects)
    room = PublicIdRelatedField(queryset=Room.objects, required=False, allow_null=True)

    class Meta:
        model = ExamSchedule
        fields = ["public_id", "exam", "class_subject", "date", "start_time", "end_time", "room"]
        validators = []


class InvigilatorSerializer(serializers.ModelSerializer):
    exam_schedule = PublicIdRelatedField(queryset=ExamSchedule.objects)
    teacher = PublicIdRelatedField(queryset=Teacher.objects)

    class Meta:
        model = Invigilator
        fields = ["public_id", "exam_schedule", "teacher"]
        validators = []


class AssessmentSerializer(serializers.ModelSerializer):
    class_subject = PublicIdRelatedField(queryset=ClassSubject.objects)
    term = PublicIdRelatedField(queryset=Term.objects)
    exam = PublicIdRelatedField(queryset=Exam.objects, required=False, allow_null=True)

    class Meta:
        model = Assessment
        fields = [
            "public_id",
            "class_subject",
            "term",
            "exam",
            "name",
            "assessment_type",
            "score_category",
            "weight",
            "max_score",
        ]
        validators = []


class QuestionSerializer(serializers.ModelSerializer):
    assessment = PublicIdRelatedField(queryset=Assessment.objects)
    # Read-only: set via QuestionImageView, never through this serializer
    # (multipart upload, not JSON — see that view's docstring).
    image_url = serializers.SerializerMethodField()

    class Meta:
        model = Question
        fields = ["public_id", "assessment", "question_type", "text", "marks", "sequence", "image_url"]
        validators = []

    def get_image_url(self, obj):
        return get_presigned_download_url(obj.image_storage_key) if obj.image_storage_key else None


class QuestionOptionSerializer(serializers.ModelSerializer):
    question = PublicIdRelatedField(queryset=Question.objects)

    class Meta:
        model = QuestionOption
        fields = ["public_id", "question", "text", "is_correct", "sequence"]
        validators = []

    def to_representation(self, instance):
        data = super().to_representation(instance)
        request = self.context.get("request")
        if request is not None and is_portal_user(request.user):
            data.pop("is_correct", None)  # the answer key is staff-only
        return data


class StudentAnswerSerializer(serializers.ModelSerializer):
    question = PublicIdRelatedField(queryset=Question.objects)
    student = PublicIdRelatedField(queryset=Student.objects)
    selected_option = PublicIdRelatedField(
        queryset=QuestionOption.objects, required=False, allow_null=True
    )

    class Meta:
        model = StudentAnswer
        fields = [
            "public_id",
            "question",
            "student",
            "selected_option",
            "text_answer",
            "is_correct",
            "marks_awarded",
            "submitted_at",
        ]
        read_only_fields = ["is_correct", "marks_awarded", "submitted_at"]
        validators = []


class ResultSerializer(serializers.ModelSerializer):
    assessment = PublicIdRelatedField(queryset=Assessment.objects)
    student = PublicIdRelatedField(queryset=Student.objects)

    class Meta:
        model = Result
        fields = ["public_id", "assessment", "student", "score", "grade", "remark", "status"]
        read_only_fields = ["grade", "remark", "status"]
        validators = []


class ResultWorkflowStateSerializer(serializers.ModelSerializer):
    result = PublicIdRelatedField(read_only=True)
    changed_by = serializers.SerializerMethodField()

    class Meta:
        model = ResultWorkflowState
        fields = ["public_id", "result", "previous_status", "new_status", "changed_by", "created_at"]

    def get_changed_by(self, obj: ResultWorkflowState) -> str | None:
        return str(obj.changed_by.public_id) if obj.changed_by_id else None
