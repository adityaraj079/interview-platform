import csv
import hmac
from io import StringIO
from itertools import islice
import os
from uuid import uuid4
import streamlit as st
from interview.models import Report, Submission
from interview.grading import grade, REVIEW_NOTICE, EXPECTED, INPUT, TASK
from interview.presence import Presence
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

presence, reports = services()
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
    st.warning('Download reports after each candidate submits. Reports are held only in memory and are lost when the app restarts or is deleted.')
    st.caption('Downloaded files are not password-encrypted.')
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
                st.code(r.code, language='python')
                for filename, contents in r.files:
                    st.download_button(f'Download {filename}', contents, file_name=filename, mime='text/csv',
                                       key=f'{submission.session_id}-{r.attempt_id}-{filename}')
                st.text(f'Printed counts: {r.stdout.strip() or "(none)"}\nExpected counts: {EXPECTED}')
                if r.stderr or r.exception:
                    st.text(r.stderr + r.exception)
                st.download_button('Download report (TXT)', report_text(submission),
                    file_name=f'interview-{submission.session_id}-{r.attempt_id}.txt', mime='text/plain',
                    key=f'download-{submission.session_id}-{r.attempt_id}')
    st.stop()

if 'identity' not in st.session_state:
    st.write('Your code, output files, printed results, name, and evaluation results will be available to the interviewer in a password-protected reports area each time you run your code. Reports are held in server memory until the app restarts; the application does not save them to a database or send emails. The interviewer can download and retain report copies.')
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
st.subheader(TASK)
st.markdown("""Read **`input.csv`** in Python. It is already in your working directory and contains 100 records with four columns (`A,B,C,D`).

**1. Create three CSV files.** Keep the header and original field values. Put each record in exactly one file.

- **`numbers.csv`** — all four fields contain only digits (0–9).
- **`characters.csv`** — all fields are filled and at least one contains a letter or other non-digit.
- **`empty.csv`** — any field is blank or whitespace only. This rule takes priority, even when another field contains text.

**2. Print the three record counts** in the order above, separated by spaces, without labels or headers. The counts must add up to 100.

**Example output**

```text
40 35 25
```

This example means 40 rows in `numbers.csv`, 35 in `characters.csv`, and 25 in `empty.csv`. Print your own counts on one line. Exclude the header row from each count.
""")
preview, resources = st.columns([3, 2])
with preview:
    st.markdown('**input.csv · First 5 records**')
    st.dataframe(list(islice(csv.DictReader(StringIO(INPUT)), 5)), hide_index=True,
                 width='stretch', row_height=26)
with resources:
    st.download_button('Download input.csv', INPUT, file_name='input.csv', mime='text/csv', on_click='ignore')
    st.caption('Use Python’s csv module or pandas. Both are available in the editor.')
    st.caption('Ctrl+Space shows suggestions. Enter or Tab accepts a suggestion. Esc dismisses it.')
with st.expander('Help with reading and writing CSV files', expanded=False):
    st.write('Choose one approach. Only input.csv is provided. Each example shows how to create the three output files once you have grouped the rows.')
    csv_tab, pandas_tab = st.tabs(['Python csv', 'pandas'])
    with csv_tab:
        st.caption('Add each row to the appropriate list with .append(row). The writer saves the original header once per file.')
        st.code('''import csv

with open("input.csv", newline="") as file:
    reader = csv.reader(file)
    header = next(reader)
    rows = list(reader)

numbers, characters, empty = [], [], []
# Group the rows here.

def save_csv(filename, records):
    with open(filename, "w", newline="") as file:
        writer = csv.writer(file)
        writer.writerow(header)
        writer.writerows(records)

save_csv("numbers.csv", numbers)
save_csv("characters.csv", characters)
save_csv("empty.csv", empty)''', language='python')
    with pandas_tab:
        st.caption('Read all fields as text and keep blank cells as empty strings. Use index=False to avoid adding an extra column.')
        st.code('''import pandas as pd

df = pd.read_csv("input.csv", dtype=str, keep_default_na=False)

# Create three filtered DataFrames named numbers, characters and empty.
# For each group, use the pattern: numbers = df[condition]

numbers.to_csv("numbers.csv", index=False)
characters.to_csv("characters.csv", index=False)
empty.to_csv("empty.csv", index=False)''', language='python')
    st.caption('Remember to print the three counts in the required order. Use len() to count rows in a list or DataFrame.')
st.write('You have 10 runs. Clear the entire editor to reset your allowance to 10.')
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
            st.session_state.submissions[report.attempt_id] = submission
            st.session_state.results[report.attempt_id] = {'verdict': grade(report), 'expected': EXPECTED}
        if received:
            st.rerun()
    except (ValueError, TypeError, KeyError, OverflowError):
        st.error('An invalid execution report was rejected.')

st.caption('Completed runs are available in the password-protected interviewer reports area. No email is sent.')
