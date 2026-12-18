from django.urls import path

from .views import (
    AccountLedgerView,
    BalanceSheetView,
    ChartAccountDetailView,
    ChartAccountListCreateView,
    ChartSeedView,
    ChartTemplateView,
    IncomeStatementView,
    JournalDetailView,
    JournalListCreateView,
    JournalReverseView,
    PeriodCloseView,
    PeriodGenerateView,
    PeriodListView,
    PeriodReopenView,
    PostingMappingView,
    TrialBalanceView,
)

urlpatterns = [
    path("accounting/accounts", ChartAccountListCreateView.as_view(), name="accounting-account-list-create"),
    path("accounting/accounts/seed", ChartSeedView.as_view(), name="accounting-account-seed"),
    path("accounting/accounts/template", ChartTemplateView.as_view(), name="accounting-account-template"),
    path("accounting/accounts/<uuid:public_id>", ChartAccountDetailView.as_view(), name="accounting-account-detail"),
    path("accounting/accounts/<uuid:public_id>/ledger", AccountLedgerView.as_view(), name="accounting-account-ledger"),
    path("accounting/posting-mappings", PostingMappingView.as_view(), name="accounting-posting-mappings"),
    path("accounting/periods", PeriodListView.as_view(), name="accounting-period-list"),
    path("accounting/periods/generate", PeriodGenerateView.as_view(), name="accounting-period-generate"),
    path("accounting/periods/<uuid:public_id>/close", PeriodCloseView.as_view(), name="accounting-period-close"),
    path("accounting/periods/<uuid:public_id>/reopen", PeriodReopenView.as_view(), name="accounting-period-reopen"),
    path("accounting/journals", JournalListCreateView.as_view(), name="accounting-journal-list-create"),
    path("accounting/journals/<uuid:public_id>", JournalDetailView.as_view(), name="accounting-journal-detail"),
    path("accounting/journals/<uuid:public_id>/reverse", JournalReverseView.as_view(), name="accounting-journal-reverse"),
    path("accounting/reports/trial-balance", TrialBalanceView.as_view(), name="accounting-trial-balance"),
    path("accounting/reports/income-statement", IncomeStatementView.as_view(), name="accounting-income-statement"),
    path("accounting/reports/balance-sheet", BalanceSheetView.as_view(), name="accounting-balance-sheet"),
]
