"""Existing staff workflows now run at their workspace URLs.

Entrance-boundary tests use the unmodified Django Client separately.
"""

from django.contrib.auth.models import User
from django.test import Client
from talent.workspace_middleware import workspace_url


class WorkspaceClient(Client):
    def force_login(self, user, backend=None):
        self.workspace_user_id = user.pk
        return super().force_login(user, backend=backend)

    def generic(self, method, path, *args, **kwargs):
        if (
            getattr(self, "workspace_user_id", None)
            and not User.objects.filter(pk=self.workspace_user_id, is_superuser=True).exists()
        ):
            path = workspace_url(path) or path
        return super().generic(method, path, *args, **kwargs)
