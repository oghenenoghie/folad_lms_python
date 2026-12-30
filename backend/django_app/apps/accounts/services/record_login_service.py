"""Creates the login for a staff member or guardian record — the counterpart
of student_service.provision_login. Linking it assigns the default role
(apps.accounts.signals)."""
from django.db import transaction

from apps.accounts.models import User
from apps.accounts.services.user_admin_service import _generate_password


class LoginExists(Exception):
    pass


@transaction.atomic
def provision_record_login(*, record, actor) -> tuple[User, str]:
    """Returns the new user and its one-time plaintext password. Without an
    email on the record, the login gets a non-deliverable placeholder."""
    if record.user_id is not None:
        raise LoginExists("this record already has a login")
    email = (record.email or "").strip().lower()
    if not email:
        email = f"{record._meta.model_name}-{record.public_id}@{record._meta.app_label}.local"
    if User.all_tenants.filter(email__iexact=email).exists():
        raise LoginExists("a login with this email address already exists")
    password = _generate_password()
    user = User.objects.create_user(
        email=email, password=password, first_name=record.first_name,
        last_name=record.last_name, organization=record.organization,
    )
    record.user = user
    record.updated_by = actor
    record.save(update_fields=["user", "updated_by", "updated_at"])
    return user, password
