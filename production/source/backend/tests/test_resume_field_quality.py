from copy import deepcopy

import pytest
from django.contrib.auth.models import User
from talent.models import CandidateProfile, Resume
from talent.resume_field_quality import validate_resume_columns
from talent.resume_processing import _apply_extracted_resume


def test_contact_links_and_work_details_do_not_become_education_or_skills():
    data = {
        'education': ['Example University · B.Tech · 2018–2022',
                      'Built mobile apps with conference calls', 'mute and call recording',
                      'Diploma in Computer Engineering', 'CGPA 8.5 Developed mobile apps',
                      'https://github.com/example/project'],
        'skills': ['Java', 'React Native', 'https://github.com/example',
                   '//github.com/example', 'Developed applications for customers', 'iOS'],
        'raw_text': 'original private source',
    }
    validate_resume_columns(data)
    assert data['education'] == ['Example University · B.Tech · 2018–2022',
                                 'Diploma in Computer Engineering', 'CGPA 8.5']
    assert data['skills'] == ['Java', 'React Native', 'iOS']
    assert data['raw_text'] == 'original private source'
    assert data['_field_quality']['review_required']
    before = deepcopy(data)
    validate_resume_columns(data)
    assert data == before


@pytest.mark.parametrize('value', ['Remote / Contract', 'Frontend & Mobile Engineering',
                                  'Redesigned Sales Orders,', 'Hybrid', 'Work from office'])
def test_work_modes_and_department_headings_are_not_employers(value):
    data = {'current_company': value}
    validate_resume_columns(data)
    assert data['current_company'] == ''
    assert data['_field_quality']['rejected']['current_company'] == value


@pytest.mark.parametrize('value', ['Remote.com', 'ContractPodAi', 'FullStory', 'ABC Engineering'])
def test_real_employers_are_retained(value):
    data = {'current_company': value, 'headline': 'Senior Engineer'}
    validate_resume_columns(data)
    assert data == {'current_company': value, 'headline': 'Senior Engineer'}


def test_valid_unusual_education_and_skills_are_retained():
    data = {'education': ['42', 'École Polytechnique', 'IIT Bombay', '2019–2023',
                          'Relevant coursework: Machine Learning'],
            'skills': ['C++', 'C#', '.NET', 'Node.js', 'CI/CD', 'Embedded Systems']}
    before = deepcopy(data)
    validate_resume_columns(data)
    assert data == before


@pytest.mark.django_db
def test_profile_merge_filters_extraction_and_preserves_candidate_answers():
    user = User.objects.create_user('field-quality-synthetic')
    profile = CandidateProfile.objects.create(
        user=user, full_name='Synthetic Person', current_company='Candidate Employer',
        current_salary_lpa=25, career_preferences={'preferred_locations': ['Mumbai']},
    )
    data = {'full_name': 'Synthetic Person', 'current_company': 'Remote / Contract',
            'skills': ['Java', 'https://github.com/example'],
            'education': ['B.Tech', 'Built apps'], 'raw_text': 'Synthetic Person',
            '_candidate_edited_fields': ['current_company'],
            'work_experiences': []}
    resume = Resume.objects.create(candidate=profile, processing_status='completed',
                                   scan_status='clean', extracted_data=deepcopy(data))
    _apply_extracted_resume(resume, data)
    profile.refresh_from_db()
    assert profile.current_company == 'Candidate Employer'
    assert profile.skills == ['Java']
    assert profile.education == ['B.Tech']
    assert profile.current_salary_lpa == 25
    assert profile.career_preferences['preferred_locations'] == ['Mumbai']
    assert data['_field_quality']['review_required']
    assert data['_auto_applied']['skills'] == ['Java']
