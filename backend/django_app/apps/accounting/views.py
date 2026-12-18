"""Thin views, fat services (§11 ARCHITECTURE.md). Business rules live in
services/; these map HTTP to a service call and a service error to a status
code (400 rule violation, 409 period locked or already posted)."""
from datetime import date

from django.db.models import Sum
from rest_framework.exceptions import ValidationError
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.accounting.domain.posting_rules import PostingLine
from apps.accounts.permissions import require_permission
from apps.core.generics import TenantListCreateAPIView, TenantRetrieveUpdateDestroyAPIView
from apps.core.responses import envelope, error_envelope
from apps.schools.models import Department, School

from .models import AccountingPeriod, ChartAccount, JournalDraft, JournalEntry
from .serializers import (
    AccountingPeriodSerializer,
    ChartAccountCreateSerializer,
    ChartAccountSerializer,
    ChartAccountUpdateSerializer,
    CloseFiscalYearSerializer,
    GeneratePeriodsSerializer,
    JournalDetailSerializer,
    JournalDraftSerializer,
    JournalListSerializer,
    ManualJournalSerializer,
    MappingUpdateSerializer,
    RejectDraftSerializer,
    ReopenPeriodSerializer,
    ReverseJournalSerializer,
    SeedChartSerializer,
)
from .services import (
    chart_service,
    draft_service,
    mapping_service,
    period_service,
    posting_service,
    report_service,
    year_end_service,
)
from .services.errors import AccountingError, DuplicatePostingError, PeriodLockedError


def _failure(exc: AccountingError):
    status = 409 if isinstance(exc, (PeriodLockedError, DuplicatePostingError)) else 400
    return error_envelope(str(exc), status=status)


def _query_date(request, name: str) -> date | None:
    raw = request.query_params.get(name)
    if not raw:
        return None
    try:
        return date.fromisoformat(raw)
    except ValueError as exc:
        raise ValidationError({name: ["use YYYY-MM-DD"]}) from exc


def _get_or_404(queryset, public_id, label: str):
    obj = queryset.filter(public_id=public_id).first()
    return obj, (None if obj else error_envelope(f"{label} not found", status=404))


# --- chart of accounts -------------------------------------------------------


class ChartAccountListCreateView(TenantListCreateAPIView):
    serializer_class = ChartAccountSerializer

    def get_queryset(self):
        qs = ChartAccount.objects.filter(deleted_at__isnull=True).select_related("parent")
        params = self.request.query_params
        if params.get("type"):
            qs = qs.filter(type=params["type"])
        if params.get("is_active") in ("true", "false"):
            qs = qs.filter(is_active=params["is_active"] == "true")
        if params.get("q"):
            qs = qs.filter(name__icontains=params["q"]) | qs.filter(account_number__startswith=params["q"])
        return qs.order_by("account_number")

    def get_permissions(self):
        code = "chart_accounts.manage" if self.request.method == "POST" else "chart_accounts.view"
        return [IsAuthenticated(), require_permission(code)()]

    def create(self, request, *args, **kwargs):
        serializer = ChartAccountCreateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        parent = None
        if data.get("parent"):
            parent, missing = _get_or_404(ChartAccount.objects, data["parent"], "parent account")
            if missing:
                return missing
        try:
            account = chart_service.create_account(
                organization=request.user.organization,
                name=data["name"],
                category=data["category"],
                account_number=data.get("account_number"),
                parent=parent,
                is_posting=data["is_posting"],
                actor=request.user,
            )
        except AccountingError as exc:
            return _failure(exc)
        return envelope(ChartAccountSerializer(account).data, message="created successfully", status=201)


class ChartAccountDetailView(TenantRetrieveUpdateDestroyAPIView):
    """No DELETE: an account that has ever existed stays in the chart and is
    deactivated instead, so history keeps resolving."""

    serializer_class = ChartAccountSerializer
    http_method_names = ["get", "patch", "head", "options"]

    def get_queryset(self):
        return ChartAccount.objects.filter(deleted_at__isnull=True).select_related("parent")

    def get_permissions(self):
        code = "chart_accounts.manage" if self.request.method == "PATCH" else "chart_accounts.view"
        return [IsAuthenticated(), require_permission(code)()]

    def patch(self, request, *args, **kwargs):
        account = self.get_object()
        serializer = ChartAccountUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            chart_service.update_account(account=account, actor=request.user, **serializer.validated_data)
        except AccountingError as exc:
            return _failure(exc)
        account.refresh_from_db()
        return envelope(ChartAccountSerializer(account).data, message="updated successfully")


class ChartSeedView(APIView):
    permission_classes = [IsAuthenticated, require_permission("chart_accounts.manage")]

    def post(self, request):
        serializer = SeedChartSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        created = chart_service.seed_default_chart(
            organization=request.user.organization,
            actor=request.user,
            include_optional=serializer.validated_data["include_optional"],
        )
        return envelope(
            {"created": ChartAccountSerializer(created, many=True).data, "count": len(created)},
            message=f"{len(created)} account(s) added",
            status=201 if created else 200,
        )


class ChartTemplateView(APIView):
    permission_classes = [IsAuthenticated, require_permission("chart_accounts.view")]

    def get(self, request):
        return envelope(
            {
                "review_status": "pending_accountant_review",
                "accounts": chart_service.template_preview(),
            }
        )


class AccountLedgerView(APIView):
    permission_classes = [IsAuthenticated, require_permission("accounting_reports.view")]

    def get(self, request, public_id):
        account, missing = _get_or_404(ChartAccount.objects, public_id, "account")
        if missing:
            return missing
        ledger = report_service.account_ledger(
            account=account, date_from=_query_date(request, "date_from"), date_to=_query_date(request, "date_to")
        )
        return envelope({"account": ChartAccountSerializer(account).data, **ledger})


# --- posting role mappings ---------------------------------------------------


class PostingMappingView(APIView):
    def get_permissions(self):
        code = "accounting_mappings.manage" if self.request.method == "PUT" else "chart_accounts.view"
        return [IsAuthenticated(), require_permission(code)()]

    def get(self, request):
        rows = mapping_service.list_mappings(organization=request.user.organization)
        return envelope(
            {
                "mappings": [
                    {
                        "role": row["role"],
                        "allowed_types": row["allowed_types"],
                        "account": ChartAccountSerializer(row["account"]).data if row["account"] else None,
                    }
                    for row in rows
                ]
            }
        )

    def put(self, request):
        serializer = MappingUpdateSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        account, missing = _get_or_404(ChartAccount.objects, serializer.validated_data["account"], "account")
        if missing:
            return missing
        try:
            mapping_service.update_mapping(
                organization=request.user.organization,
                role=serializer.validated_data["role"],
                account=account,
                actor=request.user,
            )
        except AccountingError as exc:
            return _failure(exc)
        return envelope(
            {"role": serializer.validated_data["role"], "account": ChartAccountSerializer(account).data},
            message="mapping updated",
        )


# --- periods -----------------------------------------------------------------


class PeriodListView(APIView):
    permission_classes = [IsAuthenticated, require_permission("accounting_periods.view")]

    def get(self, request):
        qs = AccountingPeriod.objects.filter(deleted_at__isnull=True)
        if request.query_params.get("fiscal_year"):
            qs = qs.filter(fiscal_year=request.query_params["fiscal_year"])
        return envelope({"results": AccountingPeriodSerializer(qs, many=True).data})


class PeriodGenerateView(APIView):
    permission_classes = [IsAuthenticated, require_permission("accounting_periods.manage")]

    def post(self, request):
        serializer = GeneratePeriodsSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            periods = period_service.generate_periods(
                organization=request.user.organization, actor=request.user, **serializer.validated_data
            )
        except AccountingError as exc:
            return _failure(exc)
        return envelope(
            {"results": AccountingPeriodSerializer(periods, many=True).data},
            message="accounting periods generated",
            status=201,
        )


class PeriodCloseView(APIView):
    permission_classes = [IsAuthenticated, require_permission("accounting_periods.manage")]

    def post(self, request, public_id):
        period, missing = _get_or_404(AccountingPeriod.objects, public_id, "accounting period")
        if missing:
            return missing
        try:
            period = period_service.close_period(period=period, actor=request.user)
        except AccountingError as exc:
            return _failure(exc)
        return envelope(AccountingPeriodSerializer(period).data, message="accounting period closed")


class PeriodReopenView(APIView):
    permission_classes = [IsAuthenticated, require_permission("accounting_periods.manage")]

    def post(self, request, public_id):
        period, missing = _get_or_404(AccountingPeriod.objects, public_id, "accounting period")
        if missing:
            return missing
        serializer = ReopenPeriodSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            period = period_service.reopen_period(
                period=period, actor=request.user, reason=serializer.validated_data["reason"]
            )
        except AccountingError as exc:
            return _failure(exc)
        return envelope(AccountingPeriodSerializer(period).data, message="accounting period reopened")


# --- journals ----------------------------------------------------------------


def _journal_queryset():
    return JournalEntry.objects.select_related("reversal_of", "reversed_by").annotate(
        total_minor=Sum("lines__debit_minor")
    )


class JournalListCreateView(TenantListCreateAPIView):
    serializer_class = JournalListSerializer

    def get_queryset(self):
        qs = _journal_queryset()
        params = self.request.query_params
        if params.get("source_type"):
            qs = qs.filter(source_type=params["source_type"])
        if (start := _query_date(self.request, "date_from")) is not None:
            qs = qs.filter(entry_date__gte=start)
        if (end := _query_date(self.request, "date_to")) is not None:
            qs = qs.filter(entry_date__lte=end)
        return qs.order_by("-entry_date", "-id")

    def get_permissions(self):
        code = "journals.post" if self.request.method == "POST" else "journals.view"
        return [IsAuthenticated(), require_permission(code)()]

    def create(self, request, *args, **kwargs):
        serializer = ManualJournalSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data

        school_ids = {line["school"] for line in data["lines"] if line.get("school")}
        department_ids = {line["department"] for line in data["lines"] if line.get("department")}
        schools = {s.public_id: s.id for s in School.objects.filter(public_id__in=school_ids)}
        departments = {d.public_id: d.id for d in Department.objects.filter(public_id__in=department_ids)}
        if school_ids - set(schools):
            return error_envelope("school not found", status=400)
        if department_ids - set(departments):
            return error_envelope("department not found", status=400)

        lines = [
            PostingLine(
                account=line["account"],
                debit_minor=line["debit_minor"],
                credit_minor=line["credit_minor"],
                description=line["description"],
                school_id=schools.get(line.get("school")),
                department_id=departments.get(line.get("department")),
            )
            for line in data["lines"]
        ]
        try:
            journal = posting_service.post_journal(
                organization=request.user.organization,
                entry_date=data["entry_date"],
                source_type=data["source_type"],
                source_event=f"{data['source_type']}.posted",
                description=data["description"],
                reference=data["reference"],
                lines=lines,
                actor=request.user,
            )
        except AccountingError as exc:
            return _failure(exc)
        detail = _journal_queryset().prefetch_related("lines__account").get(pk=journal.pk)
        return envelope(JournalDetailSerializer(detail).data, message="journal posted", status=201)


class JournalDetailView(APIView):
    permission_classes = [IsAuthenticated, require_permission("journals.view")]

    def get(self, request, public_id):
        journal = (
            _journal_queryset()
            .prefetch_related("lines__account", "lines__school", "lines__department")
            .filter(public_id=public_id)
            .first()
        )
        if journal is None:
            return error_envelope("journal not found", status=404)
        return envelope(JournalDetailSerializer(journal).data)


class JournalReverseView(APIView):
    permission_classes = [IsAuthenticated, require_permission("journals.reverse")]

    def post(self, request, public_id):
        journal, missing = _get_or_404(JournalEntry.objects, public_id, "journal")
        if missing:
            return missing
        serializer = ReverseJournalSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            reversal = posting_service.reverse_journal(
                organization=request.user.organization,
                journal=journal,
                reversal_date=serializer.validated_data["reversal_date"],
                reason=serializer.validated_data["reason"],
                actor=request.user,
            )
        except AccountingError as exc:
            return _failure(exc)
        detail = _journal_queryset().prefetch_related("lines__account").get(pk=reversal.pk)
        return envelope(JournalDetailSerializer(detail).data, message="journal reversed", status=201)


# --- reports -----------------------------------------------------------------


class TrialBalanceView(APIView):
    permission_classes = [IsAuthenticated, require_permission("accounting_reports.view")]

    def get(self, request):
        school_id = None
        if request.query_params.get("school_id"):
            school, missing = _get_or_404(School.objects, request.query_params["school_id"], "school")
            if missing:
                return missing
            school_id = school.id
        report = report_service.trial_balance(
            organization=request.user.organization,
            as_of=_query_date(request, "as_of"),
            school_id=school_id,
        )
        return envelope(
            {
                "as_of": report.as_of,
                "currency_code": request.user.organization.currency_code,
                "rows": [
                    {
                        "account": row.account_public_id,
                        "code": row.code,
                        "account_number": row.account_number,
                        "name": row.name,
                        "type": row.type,
                        "debit_minor": row.debit_minor,
                        "credit_minor": row.credit_minor,
                        "balance_minor": row.balance_minor,
                    }
                    for row in report.rows
                ],
                "total_debit_minor": report.total_debit_minor,
                "total_credit_minor": report.total_credit_minor,
                "is_balanced": report.is_balanced,
            }
        )


def _scoped_school_id(request):
    """(school_id, error_response). school_id is None when no filter is asked for."""
    raw = request.query_params.get("school_id")
    if not raw:
        return None, None
    school, missing = _get_or_404(School.objects, raw, "school")
    return (school.id if school else None), missing


def _statement_lines(lines):
    return [
        {
            "account": line.account_public_id,
            "code": line.code,
            "account_number": line.account_number,
            "name": line.name,
            "category": line.category,
            "amount_minor": line.amount_minor,
        }
        for line in lines
    ]


class IncomeStatementView(APIView):
    permission_classes = [IsAuthenticated, require_permission("accounting_reports.view")]

    def get(self, request):
        date_from = _query_date(request, "date_from")
        date_to = _query_date(request, "date_to")
        if date_from is None or date_to is None:
            raise ValidationError({"date_from": ["date_from and date_to are both required"]})
        if date_from > date_to:
            raise ValidationError({"date_from": ["date_from must not be after date_to"]})
        school_id, missing = _scoped_school_id(request)
        if missing:
            return missing
        report = report_service.income_statement(
            organization=request.user.organization, date_from=date_from, date_to=date_to, school_id=school_id
        )
        return envelope(
            {
                "date_from": report["date_from"],
                "date_to": report["date_to"],
                "currency_code": request.user.organization.currency_code,
                "revenue": _statement_lines(report["revenue"]),
                "expenses": _statement_lines(report["expenses"]),
                "total_revenue_minor": report["total_revenue_minor"],
                "total_expenses_minor": report["total_expenses_minor"],
                "net_income_minor": report["net_income_minor"],
            }
        )


class BalanceSheetView(APIView):
    permission_classes = [IsAuthenticated, require_permission("accounting_reports.view")]

    def get(self, request):
        as_of = _query_date(request, "as_of")
        if as_of is None:
            raise ValidationError({"as_of": ["as_of is required"]})
        school_id, missing = _scoped_school_id(request)
        if missing:
            return missing
        report = report_service.balance_sheet(
            organization=request.user.organization, as_of=as_of, school_id=school_id
        )
        return envelope(
            {
                "as_of": report["as_of"],
                "currency_code": request.user.organization.currency_code,
                "assets": _statement_lines(report["assets"]),
                "liabilities": _statement_lines(report["liabilities"]),
                "equity": _statement_lines(report["equity"]),
                "current_earnings_minor": report["current_earnings_minor"],
                "total_assets_minor": report["total_assets_minor"],
                "total_liabilities_minor": report["total_liabilities_minor"],
                "total_equity_minor": report["total_equity_minor"],
                "is_balanced": report["is_balanced"],
            }
        )


# --- maker-checker drafts ----------------------------------------------------


class JournalDraftListCreateView(APIView):
    def get_permissions(self):
        if self.request.method == "POST":
            code = "journals.draft"
        else:
            code = "journals.view"
        return [IsAuthenticated(), require_permission(code)()]

    def get(self, request):
        qs = JournalDraft.objects.select_related("created_by", "decided_by", "journal")
        if request.query_params.get("status"):
            qs = qs.filter(status=request.query_params["status"])
        return envelope({"results": JournalDraftSerializer(qs[:200], many=True).data})

    def post(self, request):
        serializer = ManualJournalSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        data = serializer.validated_data
        try:
            draft = draft_service.submit_draft(
                organization=request.user.organization,
                entry_date=data["entry_date"],
                source_type=data["source_type"],
                description=data["description"],
                reference=data["reference"],
                lines=data["lines"],
                actor=request.user,
            )
        except AccountingError as exc:
            return _failure(exc)
        return envelope(JournalDraftSerializer(draft).data, message="draft submitted for approval", status=201)


class JournalDraftDetailView(APIView):
    permission_classes = [IsAuthenticated, require_permission("journals.view")]

    def get(self, request, public_id):
        draft, missing = _get_or_404(JournalDraft.objects, public_id, "draft")
        if missing:
            return missing
        return envelope(JournalDraftSerializer(draft).data)


class JournalDraftApproveView(APIView):
    permission_classes = [IsAuthenticated, require_permission("journals.approve")]

    def post(self, request, public_id):
        draft, missing = _get_or_404(JournalDraft.objects, public_id, "draft")
        if missing:
            return missing
        try:
            journal = draft_service.approve_draft(
                organization=request.user.organization, draft=draft, actor=request.user
            )
        except AccountingError as exc:
            return _failure(exc)
        detail = _journal_queryset().prefetch_related("lines__account").get(pk=journal.pk)
        return envelope(JournalDetailSerializer(detail).data, message="draft approved and posted", status=201)


class JournalDraftRejectView(APIView):
    """Reject needs journals.approve, so an author who lacks it cannot
    withdraw their own draft; that is deliberate: withdrawal is a decision
    on the record too."""

    permission_classes = [IsAuthenticated, require_permission("journals.approve")]

    def post(self, request, public_id):
        draft, missing = _get_or_404(JournalDraft.objects, public_id, "draft")
        if missing:
            return missing
        serializer = RejectDraftSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            draft = draft_service.reject_draft(
                organization=request.user.organization,
                draft=draft,
                actor=request.user,
                reason=serializer.validated_data["reason"],
            )
        except AccountingError as exc:
            return _failure(exc)
        return envelope(JournalDraftSerializer(draft).data, message="draft rejected")


class FiscalYearCloseView(APIView):
    permission_classes = [IsAuthenticated, require_permission("accounting_periods.manage")]

    def post(self, request):
        serializer = CloseFiscalYearSerializer(data=request.data)
        serializer.is_valid(raise_exception=True)
        try:
            journal = year_end_service.close_fiscal_year(
                organization=request.user.organization,
                fiscal_year=serializer.validated_data["fiscal_year"],
                actor=request.user,
            )
        except AccountingError as exc:
            return _failure(exc)
        detail = _journal_queryset().prefetch_related("lines__account").get(pk=journal.pk)
        return envelope(JournalDetailSerializer(detail).data, message="fiscal year closed", status=201)
