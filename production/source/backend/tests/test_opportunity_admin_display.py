from types import SimpleNamespace

from django.contrib import admin
from talent.admin import OpportunityApplicationAdmin
from talent.models import OpportunityApplication


def test_application_admin_has_clear_candidate_links():
    display = OpportunityApplicationAdmin(OpportunityApplication, admin.site)
    application = SimpleNamespace(
        candidate_id=197,
        candidate=SimpleNamespace(full_name='Synthetic <Candidate>', email='test@example.test'),
    )
    assert display.list_display_links == ('id', 'candidate_name')
    assert display.candidate_name(application) == 'Synthetic <Candidate>'
    assert display.candidate_email(application) == 'test@example.test'
    link = str(display.candidate_details(application))
    assert '/admin/talent/candidateprofile/197/change/' in link
    assert 'Synthetic &lt;Candidate&gt;' in link
    assert 'View candidate profile' in link
    assert not display.has_add_permission(None)
    assert not display.has_delete_permission(None)
