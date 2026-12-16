from dataclasses import replace
from uuid import uuid4
from concurrent.futures import ThreadPoolExecutor
import pytest
from interview.models import Report, Submission
from interview.grading import grade, INPUT, EXPECTED, FILES, category
from interview.reports import ReportStore, report_text, export_reports, password_matches
from interview.presence import Presence


def report(**changes):
    values = dict(attempt_id=str(uuid4()), attempt_number=1, code='print(1)', stdout=EXPECTED, files={},
                  stderr='', exception='', status='success', duration_ms=1.2, truncated=False)
    values.update(changes)
    return Report.parse(values)

def outputs():
    header, *records = INPUT.splitlines()
    assert len(records) == 100 and header == 'A,B,C,D'
    groups = {name: [header] for name in FILES}
    for row in reversed(records):
        fields = row.split(',')
        assert len(fields) == 4
        index = 2 if '' in fields else 0 if ''.join(fields).isdigit() else 1
        groups[FILES[index]].append(row)
    return {name: '\r\n'.join(rows) for name, rows in groups.items()}


def test_csv_grade_checks_each_file_and_counts():
    files = outputs()
    assert grade(report(files=files, stdout=EXPECTED.replace(' ', '\n'))) == 'Output check passed'
    assert 'counts' in grade(report(files=files, stdout='100 0 0'))
    assert 'missing' in grade(report())
    assert 'header' in grade(report(files={**files, 'numbers.csv':'D,C,B,A'}))
    rows = files['numbers.csv'].splitlines()
    rows[1] = rows[2]
    assert 'incorrect rows' in grade(report(files={**files, 'numbers.csv':'\n'.join(rows)}))
    assert category(['xyz', ' ', '1', '2']) == 'empty.csv'
    assert category(['0', '234', '1', '2']) == 'numbers.csv'
    assert category(['0', '2_3', '1', '2']) == 'characters.csv'


@pytest.mark.parametrize('changes,expected', [({'status':'error', 'exception':'SyntaxError'}, 'Error'),
    ({'exception':'RuntimeError'}, 'Error'), ({'status':'timeout'}, 'Timed out'),
    ({'truncated':True}, 'Output check failed')])
def test_precedence(changes, expected):
    assert grade(report(files=outputs(), **changes)).startswith(expected)

@pytest.mark.parametrize('changes', [{'duration_ms':float('nan')}, {'code':'x'*20001}, {'truncated':1},
    {'attempt_number':True}, {'stdout':'x'*16001}, {'status':'loading'}, {'attempt_id':'no'}, {'files':{'bad.csv':'x'}}, {'files':{'numbers.csv':'x'*16001}}])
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
    submission = Submission.capture('<script>name</script>', 'session', report(code='print("original")', files=outputs()))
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
    assert data[0]['expected_output'] == EXPECTED
    assert data[0]['report']['files'] == outputs()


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
        for private in ['REPORT_PASSWORD', 'ROOM_ACCESS_CODE']:
            assert private not in content
    source = '\n'.join(p.read_text() for p in (root / 'src').glob('*.js'))
    assert 'localStorage' not in source and 'sessionStorage' not in source
