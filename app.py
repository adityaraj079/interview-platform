import hmac
import os
from uuid import uuid4
import streamlit as st
from interview.models import Report, Submission
from interview.grading import grade, REVIEW_NOTICE
from interview.presence import Presence
from interview.github_backup import GitHubBackup
from interview.reports import ReportStore, password_matches, access_token, report_text, export_reports

st.set_page_config(page_title='Python Interview Room', page_icon='🐍', layout='wide')

def setting(key, default=''):
    if key in os.environ:
        return os.environ[key]
    try:
        return st.secrets.get(key, default)
    except FileNotFoundError:
        return default

@st.cache_resource
def services():
    return Presence(), ReportStore()

@st.cache_resource
def backup_service(token, repository, branch):
    return GitHubBackup(token, repository, branch)

presence, reports = services()
backup = backup_service(str(setting('GITHUB_BACKUP_TOKEN')), str(setting('GITHUB_BACKUP_REPO')),
                        str(setting('GITHUB_BACKUP_BRANCH', 'main')))

@st.fragment(run_every='3s')
def backup_status(submission, interviewer=False):
    status = backup.status(submission)
    st.write(f'Attempt {submission.report.attempt_number} · GitHub backup: {status["state"]}')
    if status['state'] == 'Failed':
        st.warning(status['detail'])
    if status['state'] in ('Failed', 'Not saved'):
        if st.button('Retry GitHub backup', key=f'backup-{submission.session_id}-{submission.report.attempt_id}-{interviewer}'):
            backup.enqueue(submission)
            st.rerun(scope='fragment')
    if interviewer and status['state'] == 'Saved':
        st.caption('Saved file: ' + status['detail'])

st.title('Python Interview Room')
view = st.sidebar.radio('Open', ['Candidate room', 'Interviewer reports'])
if view == 'Interviewer reports':
    st.subheader('Interviewer reports')
    expected_password = str(setting('REPORT_PASSWORD'))
    authenticated = bool(expected_password) and hmac.compare_digest(
        st.session_state.get('report_access', ''), access_token(expected_password))
    if not authenticated:
        st.write('Enter the interviewer password to view or download candidate reports.')
        with st.form('report_login', clear_on_submit=True):
            password = st.text_input('Report password', type='password', max_chars=256)
            unlock = st.form_submit_button('Unlock reports')
        if unlock:
            if password_matches(password, expected_password):
                st.session_state.report_access = access_token(expected_password)
                st.rerun()
            else:
                st.error('Incorrect report password or reports access is not configured.')
        st.stop()
    if st.button('Lock reports'):
        st.session_state.pop('report_access', None)
        st.rerun()
    st.caption('This view lists reports received since this server started. Confirm GitHub backup: Saved before deleting or restarting the app. Downloaded files are not encrypted.')
    if not backup.configured:
        st.error('GitHub backups are NOT configured. Add GITHUB_BACKUP_TOKEN and GITHUB_BACKUP_REPO in Streamlit Secrets. Reports currently exist only in memory.')
    else:
        st.info('Recover older saved reports directly from the private backup repository, even after deleting this app.')
        st.link_button('Open GitHub backup repository', f'https://github.com/{backup.repository}')
    st.button('Refresh reports')
    captured = reports.snapshot()
    if not captured:
        st.info('No completed executions yet. Click Refresh reports after candidates run their code.')
    else:
        st.write(f'{len(captured)} completed execution(s)')
        st.download_button('Download all reports (JSON)', export_reports(captured),
                           file_name='interview-reports.json', mime='application/json')
        for submission in reversed(captured):
            r = submission.report
            with st.expander(f'{submission.name} · Attempt {r.attempt_number} · {submission.timestamp}'):
                st.text(f'Session: {submission.session_id}')
                st.write(grade(r))
                st.caption(REVIEW_NOTICE)
                backup_status(submission, interviewer=True)
                st.code(r.code, language='python')
                st.text(report_text(submission))
                st.download_button('Download report (TXT)', report_text(submission),
                    file_name=f'interview-{submission.session_id}-{r.attempt_id}.txt', mime='text/plain',
                    key=f'download-{submission.session_id}-{r.attempt_id}')
    st.stop()

if 'identity' not in st.session_state:
    st.write('Each time you run your code, your name, code, output, and evaluation results are shared with the interviewer. When GitHub backups are configured, the app saves these reports in a private GitHub repository, where GitHub and repository collaborators may retain and access them, including in Git history. The interviewer can also download report copies. No email is sent.')
    if not backup.configured:
        st.warning('GitHub backups are not configured. Reports are currently kept only in memory and will be lost if the app restarts.')
    with st.form('join'):
        name = st.text_input('Candidate name', max_chars=80)
        code = st.text_input('Shared room access code', type='password', max_chars=256)
        consent = st.checkbox('I acknowledge the privacy notice.')
        join = st.form_submit_button('Join room')
    if join:
        expected = str(setting('ROOM_ACCESS_CODE'))
        if not expected:
            st.error('The room access code has not been configured on the server.')
        elif not consent or not name.strip() or not hmac.compare_digest(code.encode(), expected.encode()):
            st.error('Enter your name, acknowledge the notice, and provide the correct access code.')
        else:
            st.session_state.identity = (str(uuid4()), name.strip())
            st.session_state.submissions = {}
            st.session_state.results = {}
            st.session_state.last_attempt = 0
            st.rerun()
    st.stop()

session_id, name = st.session_state.identity
header, leave = st.columns([5, 1])
header.subheader(f'Candidate: {name}')
if leave.button('Leave room'):
    presence.leave(session_id)
    st.session_state.clear()
    st.rerun()

@st.fragment(run_every='5s')
def connected():
    presence.heartbeat(session_id, name)
    st.write('Connected now: ' + ', '.join(presence.connected()))
    st.caption('Names are self-reported. Disconnected participants expire after 30 seconds.')
connected()
st.subheader('Python · Task 99991')
st.text('Write Python code to determine whether 99991 is a prime number.\n\nPrint exactly one of these results:\nPrime\nNot prime\n\nYou may use loops and if/else. Do not use input().\nYou do not need to define a function.')
st.write('You have two runs. After using both runs, you must clear the entire editor to reset your allowance to two.')
from components.python_editor import python_editor, BUILD
if not (BUILD / 'index.html').exists():
    st.error('Bundled editor assets are missing. Restore the components/python_editor/static folder from the project.')
    st.stop()
event = python_editor(session_id, list(st.session_state.submissions), st.session_state.results)
if event is not None:
    try:
        if not isinstance(event, dict) or set(event) != {'reports'} or not isinstance(event['reports'], list) or len(event['reports']) > 100:
            raise ValueError('Invalid component event')
        received = False
        for raw in event['reports']:
            report = Report.parse(raw)
            if report.attempt_id in st.session_state.submissions:
                continue
            if report.attempt_number <= st.session_state.last_attempt:
                raise ValueError('Out-of-order attempt')
            received = True
            st.session_state.last_attempt = report.attempt_number
            submission = Submission.capture(name, session_id, report)
            reports.add(submission)
            backup.enqueue(submission)
            st.session_state.submissions[report.attempt_id] = submission
            st.session_state.results[report.attempt_id] = grade(report)
        if received:
            st.rerun()
    except (ValueError, TypeError, KeyError, OverflowError):
        st.error('An invalid execution report was rejected.')

st.caption('Completed runs are available to the interviewer. Only a GitHub backup marked Saved is confirmed as backed up.')
for submission in st.session_state.submissions.values():
    backup_status(submission)
