from pathlib import Path
from streamlit.testing.v1 import AppTest

APP = str(Path(__file__).resolve().parents[1] / "app.py")

def test_join_requires_consent_and_valid_code(monkeypatch):
    monkeypatch.setenv('ROOM_ACCESS_CODE', 'test-room-code')
    app = AppTest.from_file(APP, default_timeout=20)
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
    import csv
    from io import StringIO
    from interview.grading import INPUT
    assert app.dataframe[0].value.values.tolist() == list(csv.reader(StringIO(INPUT)))[1:6]


def test_reports_require_password_and_can_be_locked():
    app = AppTest.from_file(APP, default_timeout=20)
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


def test_interviewer_can_download_captured_reports(monkeypatch):
    import streamlit as st
    from uuid import uuid4
    from interview.models import Report, Submission
    import interview.reports as report_module

    st.cache_resource.clear()
    store = report_module.ReportStore()
    store.add(Submission.capture('Test candidate', str(uuid4()), Report(
        str(uuid4()), 1, 'print(100)', '100\n', '', '', 'success', 1, False)))
    monkeypatch.setattr(report_module, 'ReportStore', lambda: store)
    app = AppTest.from_file(APP, default_timeout=20)
    app.secrets['ROOM_ACCESS_CODE'] = 'test-room-code'
    app.secrets['REPORT_PASSWORD'] = 'test-report-password'
    app.run()
    app.sidebar.radio[0].set_value('Interviewer reports').run()
    assert len(app.get('download_button')) == 0
    app.text_input[0].set_value('test-report-password')
    app.button[0].click().run()
    assert not app.exception
    assert len(app.get('download_button')) == 2
    assert any('Download reports after each candidate submits' in item.value for item in app.warning)
    assert all('GitHub backup' not in str(item.value) for item in app.markdown)
    st.cache_resource.clear()
