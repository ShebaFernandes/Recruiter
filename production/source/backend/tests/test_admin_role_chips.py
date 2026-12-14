import pytest
from django.contrib.auth.models import User
from django.test import Client, RequestFactory
from talent.admin_role_chips import ROLE_GROUPS, role_chip_context
from talent.models import CandidateProfile, CareerApplication, OpportunityApplication
from talent.opportunity_catalog import OPPORTUNITY_TITLES
from talent.staff_team import assign_role

pytestmark = pytest.mark.django_db


@pytest.fixture
def role_staff(settings):
    settings.STORAGES = {**settings.STORAGES, 'staticfiles': {
        'BACKEND': 'django.contrib.staticfiles.storage.StaticFilesStorage'}}
    owner = User.objects.create_superuser('roles-owner', 'owner@example.test', 'TestPass!123')
    member = User.objects.create_user('roles-member')
    membership = assign_role(owner, member, 'member', owner)
    membership.sections = ['candidates', 'careers']
    membership.save(update_fields=['sections'])
    assign_role(owner, member, 'member', owner)
    return owner, member


def profile(name, title, **extra):
    return CandidateProfile.objects.create(user=User.objects.create_user(name),
        full_name=name, headline=title, profile_status=extra.pop('profile_status', 'submitted'),
        **extra)


def signed_in(user):
    client = Client()
    client.force_login(user)
    return client


def test_categories_and_engineering_specialties_match_reference():
    assert [group[1] for group in ROLE_GROUPS] == [
        'Engineering', 'AI & ML', 'Product & Design', 'Business & GTM', 'Founding & 0→1',
        'Leadership',
    ]
    assert [item[1] for item in ROLE_GROUPS[0][3]] == [
        'Backend', 'Frontend/Mobile', 'Full Stack', 'DevOps/SRE', 'SDET/QA',
        'Deployment/Solution', 'Security', 'Data',
    ]


def test_role_chips_filter_saved_roles_and_keep_submission_permissions(role_staff):
    backend = profile('Backend person', 'Backend Engineer', total_experience=4,
                      experience_provenance='candidate')
    profile('Mobile person', 'Mobile Engineer')
    profile('Unrelated person', 'Accountant', skills=['Backend'])
    draft = profile('Private draft', 'Backend Engineer', profile_status='draft')
    response = signed_in(role_staff[1]).get('/workspace/candidates/', {
        'role_group': 'engineering', 'role_specialty': 'backend', 'q': 'person', 'min_years': '2',
    })
    assert response.status_code == 200
    assert list(response.context['cl'].result_list) == [backend]
    html = response.content.decode()
    assert 'Role categories' in html and 'Engineering specialties' in html
    assert 'role_group=engineering' in html and 'min_years=2' in html
    response = signed_in(role_staff[0]).get('/admin/talent/candidateprofile/', {
        'role_group': 'engineering', 'role_specialty': 'backend',
    })
    assert {item.pk for item in response.context['cl'].result_list} == {backend.pk, draft.pk}


def test_role_chips_match_chosen_roles_and_applied_job_titles(role_staff):
    chosen = profile('Chosen role', '', talent_network_role='Backend Engineer')
    applied = profile('Applied role', '')
    job_id = next(key for key, title in OPPORTUNITY_TITLES.items() if 'backend' in title.lower())
    OpportunityApplication.objects.create(candidate=applied, opportunity_id=job_id)
    response = signed_in(role_staff[1]).get('/workspace/candidates/', {
        'role_group': 'engineering', 'role_specialty': 'backend',
    })
    assert {item.pk for item in response.context['cl'].result_list} == {chosen.pk, applied.pk}


@pytest.mark.parametrize('params', [
    {'role_group': 'unknown'}, {'role_specialty': 'backend'},
    {'role_group': 'engineering', 'role_specialty': 'data-scientist'},
])
def test_invalid_role_chips_fail_closed(role_staff, params):
    profile('A person', 'Backend Engineer')
    response = signed_in(role_staff[0]).get('/admin/talent/candidateprofile/', params)
    assert response.status_code == 200
    assert response.context['cl'].result_count == 0


def test_role_links_preserve_search_and_reset_specialty_and_pagination():
    from urllib.parse import parse_qs
    request = RequestFactory().get('/', {
        'role_group': 'engineering', 'role_specialty': 'backend', 'q': 'name', 'p': '3',
        'location_term': 'Mumbai',
    })
    context = role_chip_context(request)
    engineering = parse_qs(context['admin_role_groups'][0]['url'][1:])
    assert engineering == {'q': ['name'], 'location_term': ['Mumbai']}
    ai = parse_qs(context['admin_role_groups'][1]['url'][1:])
    assert ai == {'role_group': ['ai-ml'], 'q': ['name'], 'location_term': ['Mumbai']}


def test_career_applications_do_not_show_or_apply_role_chips(role_staff):
    application = CareerApplication.objects.create(name='Career person', email='career@example.test')
    response = signed_in(role_staff[1]).get('/workspace/career-applications/', {
        'role_group': 'engineering', 'role_specialty': 'backend',
    })
    assert response.status_code == 200
    assert list(response.context['cl'].result_list) == [application]
    assert b'enter-role-chips' not in response.content
    assert b'role_chips.css' not in response.content


def test_role_filters_do_not_bypass_section_access(role_staff):
    membership = role_staff[1].staff_membership
    membership.sections = ['careers']
    membership.save(update_fields=['sections'])
    assign_role(role_staff[0], role_staff[1], 'member', role_staff[0])
    assert signed_in(role_staff[1]).get('/workspace/candidates/', {
        'role_group': 'engineering',
    }).status_code == 403


@pytest.mark.parametrize('query,field,value', [
    ('React', 'skills', ['React', 'Python']),
    ('Bengaluru', 'career_preferences', {'preferred_locations': ['Bengaluru']}),
    ('Backend', 'talent_network_role', 'Backend Engineer'),
])
def test_reference_search_matches_skills_location_and_chosen_role(role_staff, query, field, value):
    matching = profile('Matching person', '', **{field: value})
    profile('Other person', '')
    response = signed_in(role_staff[1]).get('/workspace/candidates/', {'q': query})
    assert response.status_code == 200
    assert list(response.context['cl'].result_list) == [matching]


@pytest.mark.parametrize('group', [
    'ai-ml', 'product-design', 'business-gtm', 'founding', 'leadership',
])
def test_non_engineering_categories_have_no_subroles(role_staff, group):
    response = signed_in(role_staff[0]).get('/admin/talent/candidateprofile/', {
        'role_group': group,
    })
    assert response.status_code == 200
    assert response.context['admin_role_specialties'] == []
    assert b'enter-role-specialties' not in response.content
