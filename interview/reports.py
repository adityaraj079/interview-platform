"""Process-local report collection. Contents never go to disk or an email service."""
from dataclasses import asdict
import hashlib
import hmac
import json
import threading
from .grading import TASK, FILES, EXPECTED, REVIEW_NOTICE, grade


def password_matches(supplied, expected):
    return bool(expected) and hmac.compare_digest(supplied.encode(), expected.encode())


def access_token(password):
    return hashlib.sha256(password.encode()).hexdigest() if password else ''


def report_text(submission):
    r = submission.report
    fields = [('Candidate', submission.name), ('Session ID', submission.session_id),
              ('Attempt ID', r.attempt_id), ('Attempt number', r.attempt_number),
              ('UTC timestamp (server receipt)', submission.timestamp), ('Task', TASK), ('Count order', ', '.join(FILES)),
              ('Exact code', r.code), ('stdout / Actual output', r.stdout), ('stderr', r.stderr),
              ('Exception', r.exception), ('Expected output', EXPECTED), ('Output-check status', grade(r)),
              ('Review', REVIEW_NOTICE), ('Execution duration (ms)', r.duration_ms), ('Output truncated', r.truncated)]
    fields.extend(r.files)
    return '\n\n'.join(f'{key}:\n{value}' for key, value in fields)


def export_reports(submissions):
    return json.dumps([dict(asdict(s), report={**asdict(s.report), 'files': dict(s.report.files)},
                            task=TASK, count_order=FILES, expected_output=EXPECTED,
                            output_check=grade(s.report), review=REVIEW_NOTICE)
                       for s in submissions], ensure_ascii=False, indent=2)


class ReportStore:
    """Shared across candidate/interviewer sessions in one process, until restart."""
    def __init__(self):
        self._lock = threading.Lock()
        self._reports = {}

    def add(self, submission):
        key = (submission.session_id, submission.report.attempt_id)
        with self._lock:
            if key in self._reports:
                return False
            self._reports[key] = submission
            return True

    def snapshot(self):
        with self._lock:
            return tuple(self._reports.values())
