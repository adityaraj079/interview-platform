"""Check CSV content and counts without executing candidate code."""
from collections import Counter
import csv
from io import StringIO
from pathlib import Path
import re

REVIEW_NOTICE = 'Algorithm requires interviewer review'
TASK = 'Round 2 · CSV classification'
INPUT = Path(__file__).resolve().parents[1].joinpath('input.csv').read_text(encoding='utf-8')
FILES = ('numbers.csv', 'characters.csv', 'empty.csv')


def category(row):
    if any(not value.strip() for value in row):
        return 'empty.csv'
    if all(value.isascii() and value.isdigit() for value in row):
        return 'numbers.csv'
    return 'characters.csv'


reader = csv.reader(StringIO(INPUT))
HEADER = next(reader)
GROUPS = {name: Counter() for name in FILES}
for row in reader:
    GROUPS[category(row)][tuple(row)] += 1
COUNTS = tuple(group.total() for group in GROUPS.values())
EXPECTED = ' '.join(map(str, COUNTS))


def file_checks(report):
    outputs = dict(report.files)
    checks = []
    for name in FILES:
        if name not in outputs:
            checks.append(f'{name} missing')
            continue
        try:
            rows = csv.reader(StringIO(outputs[name].removeprefix('\ufeff'), newline=''), strict=True)
            if next(rows, None) != HEADER:
                checks.append(f'{name} incorrect header')
                continue
            actual = Counter(map(tuple, rows))
            if actual != GROUPS[name]:
                checks.append(f'{name} incorrect rows ({actual.total()} records)')
        except csv.Error:
            checks.append(f'{name} invalid CSV')
    return checks


def grade(report):
    if report.status == 'timeout':
        return 'Timed out'
    if report.status == 'error' or report.exception:
        return 'Error'
    if report.truncated:
        return 'Output check failed · Output truncated'
    issues = file_checks(report)
    counts = re.split(r'[\s,]+', report.stdout.strip())
    if counts != EXPECTED.split():
        issues.append('incorrect printed counts')
    if issues:
        return 'Output check failed · ' + ' · '.join(issues)
    return 'Output check passed'
