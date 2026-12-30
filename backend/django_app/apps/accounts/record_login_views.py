"""POST /staff/{id}/login and /guardians/{id}/login."""
from django.shortcuts import get_object_or_404
from rest_framework.permissions import IsAuthenticated
from rest_framework.views import APIView

from apps.accounts.permissions import IsSuperUser
from apps.accounts.services.record_login_service import LoginExists, provision_record_login
from apps.core.responses import envelope, error_envelope


class RecordLoginView(APIView):
    # Superuser only, like the rest of user administration: a new staff
    # login comes with a role.
    permission_classes = [IsAuthenticated, IsSuperUser]
    model = None

    def post(self, request, public_id):
        record = get_object_or_404(self.model.objects.filter(deleted_at__isnull=True), public_id=public_id)
        try:
            user, password = provision_record_login(record=record, actor=request.user)
        except LoginExists as exc:
            return error_envelope(str(exc), status=409)
        return envelope(
            {"email": user.email, "generated_password": password},
            message="login created",
            status=201,
        )
