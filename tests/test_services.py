from dataclasses import replace
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor
import pytest
from interview.models import Report, Submission
from interview.grading import grade
from interview.reports import ReportStore, report_text, export_reports, password_matches
from interview.presence import Presence


def report(**changes):
    values = dict(attempt_id=str(uuid4()), attempt_number=1, code='print("Prime")', stdout='Prime\n',
                  stderr='', exception='', status='success', duration_ms=1.2, truncated=False)
    values.update(changes)
    return Report.parse(values)

@pytest.mark.parametrize('output', ['Prime', 'prime', '  PrImE\n'])
def test_pass(output):
    assert grade(report(stdout=output)) == 'Output check passed'

@pytest.mark.parametrize('output', ['Not prime', '', 'Prime because it has no divisors'])
def test_fail(output):
    assert grade(report(stdout=output)) == 'Output check failed'

@pytest.mark.parametrize('changes,expected', [({'status':'error', 'exception':'SyntaxError'}, 'Error'),
    ({'exception':'RuntimeError'}, 'Error'), ({'status':'timeout'}, 'Timed out'),
    ({'truncated':True}, 'Output check failed')])
def test_precedence(changes, expected):
    assert grade(report(**changes)) == expected

@pytest.mark.parametrize('changes', [{'duration_ms':float('nan')}, {'code':'x'*20001}, {'truncated':1},
    {'attempt_number':True}, {'stdout':'x'*16001}, {'status':'loading'}, {'attempt_id':'no'}])
def test_invalid(changes):
    with pytest.raises(ValueError): report(**changes)

def test_presence():
    now = [0]
    p = Presence(clock=lambda: now[0])
    p.heartbeat('a', 'Same'); p.heartbeat('b', 'Same'); p.heartbeat('a', 'Same')
    assert p.connected() == ['Same', 'Same']
    p.leave('a'); assert p.connected() == ['Same']
    now[0] = 31; assert p.connected() == []

def test_report_snapshot_and_deduplication():
    import json
    submission = Submission.capture('<script>name</script>', 'session', report(code='print("original")'))
    store = ReportStore()
    assert store.add(submission)
    assert not store.add(replace(submission, report=replace(submission.report, code='edited')))
    assert store.snapshot() == (submission,)
    text = report_text(submission)
    assert 'print("original")' in text
    assert 'Algorithm requires interviewer review' in text
    data = json.loads(export_reports(store.snapshot()))
    assert data[0]['report']['code'] == 'print("original")'
    assert data[0]['name'] == '<script>name</script>'
    assert data[0]['expected_output'] == 'Prime'


def test_concurrent_reports_and_duplicate_names():
    store = ReportStore()
    a = Submission.capture('Same', 'session-a', report())
    b = Submission.capture('Same', 'session-b', report())
    with ThreadPoolExecutor(max_workers=8) as pool:
        list(pool.map(store.add, [a, b]*20))
    assert len(store.snapshot()) == 2
    assert ReportStore().snapshot() == ()  # no durable storage


def test_report_password():
    assert password_matches('test-report-password', 'test-report-password')
    assert not password_matches('1199', 'test-report-password')
    assert not password_matches('', '')

def test_frontend_has_no_server_secrets_or_persistent_storage():
    from pathlib import Path
    root = Path(__file__).resolve().parents[1] / 'components/python_editor/frontend'
    scripts = list((root / 'src').glob('*.js')) + list((root.parent / 'static/assets').glob('*.js'))
    assert scripts
    for script in scripts:
        content = script.read_text()
        for private in ['REPORT_PASSWORD', 'ROOM_ACCESS_CODE', 'GITHUB_BACKUP_TOKEN']:
            assert private not in content
    source = '\n'.join(p.read_text() for p in (root / 'src').glob('*.js'))
    assert 'localStorage' not in source and 'sessionStorage' not in source
