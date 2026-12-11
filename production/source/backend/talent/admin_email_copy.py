"""Copy addresses only from the current permission-scoped, filtered admin queryset."""
from copy import copy

from django.core.exceptions import PermissionDenied
from django.http import JsonResponse
from django.urls import path, reverse
from django.views.decorators.http import require_GET


class EmailCopyAdminMixin:
    email_copy_field = 'email'

    def email_copy_urls(self):
        return [path('copy-emails/', self.admin_site.admin_view(require_GET(self.copy_emails)),
                     name=f'{self.opts.app_label}_{self.opts.model_name}_copy_emails')]

    def get_urls(self):
        return self.email_copy_urls() + super().get_urls()

    def copy_emails(self, request):
        if not self.has_view_permission(request):
            raise PermissionDenied
        scoped = copy(request)
        scoped.path = scoped.path_info = reverse(
            f'admin:{self.opts.app_label}_{self.opts.model_name}_changelist'
        )
        scoped.GET = request.GET.copy()
        for key in ('p', 'all', 'e'):
            scoped.GET.pop(key, None)
        changelist = self.get_changelist_instance(scoped)
        addresses = changelist.queryset.prefetch_related(None).order_by().values_list(
            self.email_copy_field, flat=True
        )
        emails = list(dict.fromkeys(value.strip() for value in addresses.iterator()
                                   if value and value.strip()))
        response = JsonResponse({'emails': emails})
        response['Cache-Control'] = 'private, no-store'
        return response
