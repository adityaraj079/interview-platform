REVIEW_NOTICE = 'Algorithm requires interviewer review'
EXPECTED = 'Prime'

def grade(report):
    if report.status == 'timeout':
        return 'Timed out'
    if report.status == 'error' or report.exception:
        return 'Error'
    if not report.truncated and report.stdout.strip().casefold() == 'prime':
        return 'Output check passed'
    return 'Output check failed'
