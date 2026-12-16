"""Bounded, immutable browser reports. Browser evidence is untrusted."""
from dataclasses import dataclass
from datetime import datetime, timezone
import json
import math
from uuid import UUID
from .grading import FILES

MAX_CODE = 20000
MAX_OUTPUT = 16000

@dataclass(frozen=True)
class Report:
    attempt_id: str
    attempt_number: int
    code: str
    stdout: str
    stderr: str
    exception: str
    status: str
    duration_ms: float
    truncated: bool
    files: tuple[tuple[str, str], ...] = ()

    @classmethod
    def parse(cls, value):
        if not isinstance(value, dict) or len(json.dumps(value).encode()) > 300000:
            raise ValueError('Invalid or oversized execution report')
        if set(value) != set(cls.__dataclass_fields__):
            raise ValueError('Unexpected report fields')
        for key, limit in [('code', MAX_CODE), ('stdout', MAX_OUTPUT), ('stderr', MAX_OUTPUT), ('exception', 4000)]:
            if not isinstance(value[key], str) or len(value[key]) > limit:
                raise ValueError('Invalid report text')
        if not isinstance(value['attempt_id'], str) or str(UUID(value['attempt_id'])) != value['attempt_id']:
            raise ValueError('Invalid attempt ID')
        if type(value['attempt_number']) is not int or not 1 <= value['attempt_number'] <= 1000000:
            raise ValueError('Invalid attempt number')
        if value['status'] not in ('success', 'error', 'timeout') or type(value['truncated']) is not bool:
            raise ValueError('Invalid execution status')
        duration = value['duration_ms']
        if type(duration) not in (int, float) or not math.isfinite(duration) or not 0 <= duration <= 86400000:
            raise ValueError('Invalid duration')
        files = value['files']
        if not isinstance(files, dict) or not set(files).issubset(FILES):
            raise ValueError('Invalid filenames')
        if any(not isinstance(data, str) or len(data.encode('utf-8')) > 16000 for data in files.values()):
            raise ValueError('Invalid CSV output')
        return cls(**{**value, 'files': tuple(files.items())})

@dataclass(frozen=True)
class Submission:
    name: str
    session_id: str
    timestamp: str
    report: Report

    @classmethod
    def capture(cls, name, session_id, report):
        return cls(name, session_id, datetime.now(timezone.utc).isoformat(), report)
