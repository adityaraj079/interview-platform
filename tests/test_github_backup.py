import base64
from dataclasses import replace
import json
from uuid import uuid4

import requests
from interview.github_backup import GitHubBackup
from interview.models import Report, Submission


def submission():
    return Submission.capture('Candidate <name>', str(uuid4()), Report.parse({
        'attempt_id': str(uuid4()), 'attempt_number': 1, 'code': 'print("Prime")',
        'stdout': 'Prime\n', 'stderr': '', 'exception': '', 'status': 'success',
        'duration_ms': 10, 'truncated': False,
    }))


class Response:
    def __init__(self, status, data=None):
        self.status_code, self.data = status, data or {}

    def json(self):
        return self.data


class GitHub:
    def __init__(self, private=True):
        self.private, self.files, self.calls = private, {}, []
        self.fail_write = False
        self.lost_ack = False

    def request(self, method, url, **kwargs):
        self.calls.append((method, url, kwargs))
        if '/contents/' not in url:
            return Response(200, {'private': self.private})
        if method == 'GET':
            if url not in self.files:
                return Response(404)
            return Response(200, {'type': 'file', 'encoding': 'base64', 'content': self.files[url]})
        if self.fail_write:
            return Response(403)
        if url in self.files:
            return Response(422)
        self.files[url] = kwargs['json']['content']
        if self.lost_ack:
            raise requests.Timeout('sensitive provider message must never be displayed')
        return Response(201)


def service(http):
    return GitHubBackup(token='fake-token', repository='owner/private-reports', http=http)


def wait(backup):
    # Wait for currently submitted jobs without shutting down retries.
    backup._executor.submit(lambda: None).result(timeout=5)


def test_exact_snapshot_saved_once_and_recoverable_without_app():
    http = GitHub()
    backup = service(http)
    original = submission()
    try:
        backup.enqueue(original)
        backup.enqueue(original)
        wait(backup)
        assert backup.status(original)['state'] == 'Saved'
        backup.enqueue(original)
        assert sum(method == 'PUT' for method, _, _ in http.calls) == 1
        document = json.loads(base64.b64decode(next(iter(http.files.values()))))
        assert document['name'] == original.name
        assert document['report']['code'] == original.report.code
        assert document['report']['stdout'] == original.report.stdout
        assert document['review'] == 'Algorithm requires interviewer review'
        assert document['output_check'] == 'Output check passed'
        assert original.name not in backup.path(original)
        # A fresh process can confirm the same remote file, with no duplicate write.
        restarted = service(http)
        try:
            restarted.enqueue(original)
            wait(restarted)
            assert restarted.status(original)['state'] == 'Saved'
            assert sum(method == 'PUT' for method, _, _ in http.calls) == 1
        finally:
            restarted.close()
    finally:
        backup.close()


def test_public_repository_rejected_without_sending_submission_contents():
    http = GitHub(private=False)
    backup = service(http)
    s = submission()
    try:
        backup.enqueue(s); wait(backup)
        assert backup.status(s)['state'] == 'Failed'
        assert 'private' in backup.status(s)['detail']
        assert [method for method, _, _ in http.calls] == ['GET']
        assert not http.files
    finally:
        backup.close()


def test_failed_save_retry_preserves_snapshot_and_recovers_lost_ack():
    http = GitHub()
    backup = service(http)
    s = submission()
    try:
        http.fail_write = True
        backup.enqueue(s); wait(backup)
        assert backup.status(s)['state'] == 'Failed'
        http.fail_write = False
        http.lost_ack = True
        backup.enqueue(s); wait(backup)
        assert backup.status(s)['state'] == 'Failed'
        assert 'sensitive' not in backup.status(s)['detail']
        http.lost_ack = False
        backup.enqueue(s); wait(backup)
        assert backup.status(s)['state'] == 'Saved'
        assert len(http.files) == 1
        assert json.loads(base64.b64decode(next(iter(http.files.values()))))['report']['code'] == s.report.code
    finally:
        backup.close()


def test_never_overwrites_conflicting_attempt():
    http = GitHub()
    s = submission()
    first = service(http)
    first.enqueue(s); first.close()
    original_files = dict(http.files)
    second = service(http)
    try:
        second.enqueue(replace(s, report=replace(s.report, code='changed'))); wait(second)
        assert second.status(s)['state'] == 'Failed'
        assert 'not overwritten' in second.status(s)['detail']
        assert http.files == original_files
    finally:
        second.close()


def test_missing_configuration_does_not_send_requests():
    http = GitHub()
    backup = GitHubBackup(http=http)
    s = submission()
    backup.enqueue(s)
    assert backup.status(s)['state'] == 'Not configured'
    assert not http.calls
    backup.close()


def test_multiple_candidates_and_errors_are_backed_up():
    http = GitHub()
    backup = service(http)
    items = [submission() for _ in range(5)]
    items[0] = replace(items[0], report=replace(items[0].report, status='timeout'))
    items[1] = replace(items[1], report=replace(items[1].report, status='error', exception='ValueError'))
    try:
        for item in items:
            backup.enqueue(item)
        wait(backup)
        assert len(http.files) == 5
        assert all(backup.status(item)['state'] == 'Saved' for item in items)
    finally:
        backup.close()
