import importlib.util
from types import SimpleNamespace
from pathlib import Path
spec=importlib.util.spec_from_file_location('cleanup',Path(__file__).with_name('clean_candidate_columns.py'))
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
def test_links_not_skills():
 assert m.clean_list(['Java','https://github.com/test','React Native','Java'])==['Java','React Native']
def test_education():
 assert m.clean_list(['B.Tech Computer Science','University of Example','Built mobile apps','https://linkedin.com/in/test','CGPA 8.2 Built mobile apps'],True)==['B.Tech Computer Science','University of Example','CGPA 8.2']
def test_protect_candidate_changes():
 p=SimpleNamespace(skills=['Java','https://x'],education=['B.Tech'],current_company='Remote')
 r=SimpleNamespace(extracted_data={'_auto_applied':{'skills':p.skills,'education':p.education,'current_company':'Old'}})
 assert m.proposed_changes(p,r,{'skills'})=={}
def test_unusual_school_preserved():
 assert m.clean_list(['42','École Polytechnique','IIT Bombay','2015–2019'],True)==['42','École Polytechnique','IIT Bombay','2015–2019']
import pytest
@pytest.mark.django_db(transaction=True)
def test_journal_and_preserve_candidate_answers():
 from django.contrib.auth.models import User
 from talent.models import CandidateProfile,Resume
 user=User.objects.create(username='cleanup-synthetic')
 p=CandidateProfile.objects.create(user=user,full_name='Test Person',skills=['Java','https://github.com/test'],education=['B.Tech','Built mobile apps'],current_company='Remote',current_salary_lpa=25,career_preferences={'preferred_locations':['Mumbai']})
 initial={k:getattr(p,k) for k in ['skills','education','current_company']}
 r=Resume.objects.create(candidate=p,original_name='synthetic.pdf',processing_status='completed',scan_status='clean',extracted_data={'full_name':'Test Person','_auto_applied':initial,'_candidate_edited_fields':[]})
 assert m.run(False)['profiles']==1
 p.refresh_from_db();assert p.skills==initial['skills']
 assert m.run(True)['profiles']==1
 p.refresh_from_db();r.refresh_from_db()
 assert p.skills==['Java'] and p.education==['B.Tech'] and p.current_company==''
 assert p.current_salary_lpa==25 and p.career_preferences=={'preferred_locations':['Mumbai']}
 journal=r.extracted_data['_column_cleanup_history'][-1]
 assert journal['before']==initial
 assert 'profiles' not in m.run(True)
 # Verify before values restore all changed fields exactly.
 for k,v in journal['before'].items():setattr(p,k,v)
 p.save(update_fields=list(journal['before']))
 p.refresh_from_db();assert all(getattr(p,k)==v for k,v in initial.items())
