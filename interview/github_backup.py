"""Private GitHub backups. All HTTP calls are server-side; payloads are never logged."""
import base64
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
import json
import re
import threading
from urllib.parse import quote
from uuid import UUID

import requests
from .reports import export_reports


class BackupError(Exception):
    """Safe, user-facing error, never a raw provider response."""


class GitHubBackup:
    def __init__(self, token='', repository='', branch='main', http=None):
        self.token, self.repository, self.branch = token, repository, branch
        self.http = http or requests.Session()
        self.configured = bool(token and re.fullmatch(r'[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+', repository) and branch)
        self._lock = threading.Lock()
        self._records = {}  # IDs and status only; queued immutable snapshots stay in memory.
        self._pending = 0
        self._executor = ThreadPoolExecutor(max_workers=1, thread_name_prefix='report-backup')

    @staticmethod
    def key(submission):
        return submission.session_id, submission.report.attempt_id

    @staticmethod
    def path(submission):
        day = datetime.fromisoformat(submission.timestamp).date().isoformat()
        session = str(UUID(submission.session_id))
        attempt = str(UUID(submission.report.attempt_id))
        return f'submissions/{day}/{session}/{attempt}.json'

    def status(self, submission):
        with self._lock:
            return dict(self._records.get(self.key(submission), {
                'state': 'Not configured' if not self.configured else 'Not saved', 'detail': ''}))

    def enqueue(self, submission):
        if not self.configured:
            return
        key = self.key(submission)
        with self._lock:
            if self._records.get(key, {}).get('state') in ('Saving', 'Saved'):
                return
            if self._pending >= 32:
                self._records[key] = {'state': 'Failed', 'detail': 'Backup queue is busy. Retry shortly.'}
                return
            self._records[key] = {'state': 'Saving', 'detail': ''}
            self._pending += 1
        self._executor.submit(self._save, submission)

    def _request(self, method, url, **kwargs):
        try:
            return self.http.request(method, url, headers={
                'Authorization': f'Bearer {self.token}',
                'Accept': 'application/vnd.github+json',
                'X-GitHub-Api-Version': '2022-11-28',
            }, timeout=(5, 15), allow_redirects=False, **kwargs)
        except requests.RequestException:
            raise BackupError('GitHub could not be reached. Retry the backup.') from None

    def _existing(self, url, payload):
        response = self._request('GET', url, params={'ref': self.branch})
        if response.status_code == 404:
            return False
        if response.status_code != 200:
            raise BackupError('Cannot read backups. Check token permissions, branch, and GitHub rate limits.')
        data = response.json()
        if data.get('type') == 'file' and data.get('encoding') == 'base64':
            content = base64.b64decode(data.get('content', '').replace('\n', ''), validate=True)
            if content == payload:
                return True
        raise BackupError('A different file already exists for this attempt. It was not overwritten.')

    def _upload(self, submission):
        root = f'https://api.github.com/repos/{self.repository}'
        # Check before EVERY write; never send submission contents to a public repository.
        metadata = self._request('GET', root)
        if metadata.status_code != 200:
            raise BackupError('Cannot access backup repository. Check its name and token permissions.')
        if metadata.json().get('private') is not True:
            raise BackupError('Backup repository must be private. No submission was uploaded.')
        path = self.path(submission)
        url = f'{root}/contents/{quote(path, safe="/")}'
        # One standalone JSON object per attempt, including code, stdout and evaluation.
        payload = (json.dumps(json.loads(export_reports([submission]))[0], ensure_ascii=False, indent=2) + '\n').encode()
        if self._existing(url, payload):
            return path
        response = self._request('PUT', url, json={
            'message': f'Back up interview attempt {submission.report.attempt_id}',
            'content': base64.b64encode(payload).decode(), 'branch': self.branch,
        })
        if response.status_code == 201:
            return path
        # A concurrent write or lost response may have created the exact file already.
        if response.status_code in (409, 422) and self._existing(url, payload):
            return path
        raise BackupError('GitHub did not confirm the save. Check permissions/rate limits, then retry.')

    def _save(self, submission):
        try:
            path = self._upload(submission)
            result = {'state': 'Saved', 'detail': path}
        except BackupError as error:
            result = {'state': 'Failed', 'detail': str(error)}
        except Exception:
            # Do not leak provider responses, credentials, names, or code into logs/UI errors.
            result = {'state': 'Failed', 'detail': 'Backup could not be confirmed. Retry the backup.'}
        with self._lock:
            self._records[self.key(submission)] = result
            self._pending -= 1

    def close(self):
        self._executor.shutdown(wait=True)
