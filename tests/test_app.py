from streamlit.testing.v1 import AppTest

def test_join_requires_consent_and_valid_code(monkeypatch):
    monkeypatch.setenv('ROOM_ACCESS_CODE', 'test-room-code')
    app = AppTest.from_file('app.py', default_timeout=20)
    app.secrets['ROOM_ACCESS_CODE'] = 'test-room-code'
    app.secrets['REPORT_PASSWORD'] = 'test-report-password'
    app.run()
    assert not app.exception
    app.text_input[0].set_value('Candidate')
    app.text_input[1].set_value('wrong')
    app.checkbox[0].check()
    app.button[0].click().run()
    assert len(app.error) == 1
    app.text_input[1].set_value('test-room-code')
    app.button[0].click().run()
    assert not app.exception
    assert app.session_state['identity'][1] == 'Candidate'
    assert not app.session_state['submissions']


def test_reports_require_password_and_can_be_locked():
    app = AppTest.from_file('app.py', default_timeout=20)
    app.secrets['ROOM_ACCESS_CODE'] = 'test-room-code'
    app.secrets['REPORT_PASSWORD'] = 'test-report-password'
    app.run()
    app.sidebar.radio[0].set_value('Interviewer reports').run()
    assert len(app.get('download_button')) == 0
    app.text_input[0].set_value('test-room-code')
    app.button[0].click().run()
    assert len(app.error) == 1
    assert len(app.get('download_button')) == 0
    app.text_input[0].set_value('test-report-password')
    app.button[0].click().run()
    assert not app.exception
    assert app.button[0].label == 'Lock reports'
    app.button[0].click().run()
    assert app.text_input[0].label == 'Report password'
    assert len(app.get('download_button')) == 0


def test_interviewer_sees_saved_backup_without_exposing_token(monkeypatch):
    import streamlit as st
    from uuid import uuid4
    from interview.models import Report, Submission
    import interview.reports as report_module
    import interview.github_backup as backup_module

    st.cache_resource.clear()
    store = report_module.ReportStore()
    captured = Submission.capture('Backup candidate', str(uuid4()), Report(
        str(uuid4()), 1, 'print("Prime")', 'Prime\n', '', '', 'success', 1, False))
    store.add(captured)
    monkeypatch.setattr(report_module, 'ReportStore', lambda: store)

    class SavedBackup:
        configured = True
        repository = 'owner/private-reports'
        def __init__(self, *args): pass
        def status(self, submission):
            return {'state': 'Saved', 'detail': 'submissions/test/report.json'}

    monkeypatch.setattr(backup_module, 'GitHubBackup', SavedBackup)
    app = AppTest.from_file('app.py', default_timeout=20)
    app.secrets['ROOM_ACCESS_CODE'] = 'test-room-code'
    app.secrets['REPORT_PASSWORD'] = 'test-report-password'
    app.secrets['GITHUB_BACKUP_TOKEN'] = 'fake-server-only-token'
    app.run()
    app.sidebar.radio[0].set_value('Interviewer reports').run()
    app.text_input[0].set_value('test-report-password')
    app.button[0].click().run()
    assert not app.exception
    assert any('GitHub backup: Saved' in item.value for item in app.markdown)
    assert all('fake-server-only-token' not in str(item.value) for item in app.markdown)
    st.cache_resource.clear()
