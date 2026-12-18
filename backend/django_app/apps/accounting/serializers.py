from rest_framework import serializers

from apps.accounting.domain.chart_template import ROLE_ACCOUNT_TYPES
from apps.accounting.domain.numbering import AccountCategory

from .models import AccountingPeriod, ChartAccount, JournalDraft, JournalEntry, LedgerEntry


class ChartAccountSerializer(serializers.ModelSerializer):
    parent = serializers.SlugRelatedField(slug_field="public_id", read_only=True)

    class Meta:
        model = ChartAccount
        fields = [
            "public_id",
            "parent",
            "level",
            "is_posting",
            "code",
            "account_number",
            "category",
            "name",
            "type",
            "is_system",
            "is_active",
        ]
        read_only_fields = fields


class ChartAccountCreateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=255)
    category = serializers.ChoiceField(choices=[c.value for c in AccountCategory])
    account_number = serializers.RegexField(r"^\d{4}$", required=False, allow_null=True)
    parent = serializers.UUIDField(required=False, allow_null=True)
    is_posting = serializers.BooleanField(required=False, default=True)


class ChartAccountUpdateSerializer(serializers.Serializer):
    name = serializers.CharField(max_length=255, required=False)
    account_number = serializers.RegexField(r"^\d{4}$", required=False)
    is_active = serializers.BooleanField(required=False)


class SeedChartSerializer(serializers.Serializer):
    include_optional = serializers.BooleanField(required=False, default=False)


class MappingUpdateSerializer(serializers.Serializer):
    role = serializers.ChoiceField(choices=sorted(ROLE_ACCOUNT_TYPES))
    account = serializers.UUIDField()


class AccountingPeriodSerializer(serializers.ModelSerializer):
    class Meta:
        model = AccountingPeriod
        fields = [
            "public_id",
            "fiscal_year",
            "period_number",
            "name",
            "start_date",
            "end_date",
            "status",
            "closed_at",
            "reopened_at",
            "reopen_reason",
        ]
        read_only_fields = fields


class GeneratePeriodsSerializer(serializers.Serializer):
    fiscal_year = serializers.IntegerField(min_value=1990, max_value=2200)
    start_month = serializers.IntegerField(min_value=1, max_value=12, required=False, default=1)


class ReopenPeriodSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=500)


class LedgerLineOutSerializer(serializers.ModelSerializer):
    account_code = serializers.CharField(source="account.code")
    account_number = serializers.CharField(source="account.account_number")
    account_name = serializers.CharField(source="account.name")
    school = serializers.SlugRelatedField(slug_field="public_id", read_only=True)
    department = serializers.SlugRelatedField(slug_field="public_id", read_only=True)

    class Meta:
        model = LedgerEntry
        fields = [
            "account_code",
            "account_number",
            "account_name",
            "school",
            "department",
            "debit_minor",
            "credit_minor",
            "description",
        ]


class JournalListSerializer(serializers.ModelSerializer):
    reversal_of = serializers.SlugRelatedField(slug_field="public_id", read_only=True)
    total_minor = serializers.IntegerField(read_only=True)
    is_reversed = serializers.SerializerMethodField()

    class Meta:
        model = JournalEntry
        fields = [
            "public_id",
            "entry_date",
            "source_type",
            "source_event",
            "reference",
            "description",
            "currency_code",
            "reversal_of",
            "is_reversed",
            "total_minor",
            "created_at",
        ]

    def get_is_reversed(self, obj) -> bool:
        return hasattr(obj, "reversed_by")


class JournalDetailSerializer(JournalListSerializer):
    lines = LedgerLineOutSerializer(many=True, read_only=True)
    reversal_reason = serializers.CharField(read_only=True)

    class Meta(JournalListSerializer.Meta):
        fields = [*JournalListSerializer.Meta.fields, "reversal_reason", "lines"]


class ManualLineSerializer(serializers.Serializer):
    account = serializers.CharField(max_length=64, help_text="Chart account code")
    debit_minor = serializers.IntegerField(min_value=0, default=0)
    credit_minor = serializers.IntegerField(min_value=0, default=0)
    description = serializers.CharField(max_length=500, required=False, allow_blank=True, default="")
    school = serializers.UUIDField(required=False, allow_null=True)
    department = serializers.UUIDField(required=False, allow_null=True)


class ManualJournalSerializer(serializers.Serializer):
    # Only these two. A client must never be able to stamp a journal as a
    # fee invoice or payment: those come from the fee module, not the API.
    source_type = serializers.ChoiceField(choices=["manual", "opening_balance"], default="manual")
    entry_date = serializers.DateField()
    description = serializers.CharField(max_length=500)
    reference = serializers.CharField(max_length=255, required=False, allow_blank=True, default="")
    lines = ManualLineSerializer(many=True, min_length=2)


class ReverseJournalSerializer(serializers.Serializer):
    reversal_date = serializers.DateField()
    reason = serializers.CharField(max_length=500)


class JournalDraftSerializer(serializers.ModelSerializer):
    created_by = serializers.UUIDField(source="created_by.public_id", read_only=True, default=None)
    decided_by = serializers.UUIDField(source="decided_by.public_id", read_only=True, default=None)
    journal = serializers.UUIDField(source="journal.public_id", read_only=True, default=None)

    class Meta:
        model = JournalDraft
        fields = [
            "public_id", "status", "entry_date", "source_type", "reference", "description", "lines",
            "created_by", "created_at", "decided_by", "decided_at", "decision_note", "journal",
        ]
        read_only_fields = fields


class RejectDraftSerializer(serializers.Serializer):
    reason = serializers.CharField(max_length=500)


class CloseFiscalYearSerializer(serializers.Serializer):
    fiscal_year = serializers.IntegerField(min_value=1990, max_value=2200)
