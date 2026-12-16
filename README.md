# Python Interview Room

A Python Streamlit app for small coding interviews. Candidates get private editors and results. The interviewer views and downloads all completed runs in a password-protected reports area. No email provider, API key, database, Node installation, or npm build is needed to run it.

## Run locally

Use Python 3.10–3.13. From this folder:

```sh
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
streamlit run app.py
```

Open http://localhost:8501. For a fresh checkout, copy `.streamlit/secrets.toml.example` to `.streamlit/secrets.toml` and set the following before starting. If you already have a local secrets file, keep it:

```toml
ROOM_ACCESS_CODE = "your-candidate-room-code"
REPORT_PASSWORD = "your-private-interviewer-password"
```

These settings may also be supplied through server environment variables. Real secrets are ignored by Git. Keep the bundled `components/python_editor/static/` folder when copying or hosting the project. Streamlit serves those assets directly.

## Deploy on Streamlit Community Cloud

1. Sign in at https://share.streamlit.io with GitHub and choose **Create app**.
2. Select repository **adityaraj079/interview-platform**, branch **main**, and main file **app.py**.
3. Open **Advanced settings**, select **Python 3.12**, and add the two secret settings shown above with your private values. Do not commit real passwords to GitHub.
4. Save the settings and click **Deploy**. Streamlit installs `requirements.txt`; the browser editor assets are already bundled, so no npm/build command is needed.
5. Share the resulting app URL and room code with candidates. Use **Interviewer reports** with your separate password to review/download submissions.

Cloud restart, reboot, sleep or redeployment clears in-memory reports. Download them before stopping or updating the app. There is no database or external email/API setup.

See the official [deployment guide](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app) and [secrets settings](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management).

## Conduct an interview

1. Candidates open the same running Streamlit instance, choose **Candidate room**, enter a name and the room code, and acknowledge the privacy notice.
2. Open the app in your own browser and choose **Interviewer reports** in the sidebar.
3. Enter the separate report password and click **Unlock reports**.
4. Click **Refresh reports** after candidates run their code. Expand a report to review it; download an individual TXT report or all reports as JSON.
5. Download reports before stopping/restarting the server. Click **Lock reports** when finished viewing them.

Candidates on other computers need a reachable address for the same running app; their own `localhost` does not point to your computer. Use HTTPS for a remotely hosted room. Share the room code with candidates; keep the report password private. Reports are not included in the candidate view or sent to unauthenticated viewers. Names are self-reported, not verified identities.

The report password protects viewing and downloading within the app. Downloaded TXT/JSON files are **not encrypted or password-protected files**; anyone with those files can read them. Locking reports prevents further access through that app session but cannot revoke files already downloaded.

## Runs and reports

The editor starts empty. Python and CSV suggestions appear as you type. Ctrl+Space opens the list, Enter or Tab accepts the selected item, and Esc dismisses the list. The editor pairs brackets and quotes and uses four-space indentation. Each candidate gets 100 runs until they delete all editor content (whitespace is ignored). Ordinary edits do not restore the allowance. Success, wrong output, syntax/runtime errors and timeouts consume one run. Loading failures before execution do not. The editor is locked during execution. Clearing it restores the allowance to 100 and clears the displayed result without altering any captured report. Attempt numbers keep increasing within the session.

Each report includes the candidate name, session and attempt IDs, attempt number, UTC server-receipt timestamp, task number, exact executed code, stdout, stderr, exception, expected/actual output, evaluation, execution duration and truncation status. Reports from different candidate sessions are collected in a locked process-local memory store; repeated component events do not duplicate them. They survive candidate departures, editor resets and browser disconnections once received by the server.

## Execution and assessment

Python runs once in a fresh Pyodide Web Worker in the browser, never on the Streamlit server. Modern browsers need WebAssembly, JavaScript and Web Workers. Internet access to `cdn.jsdelivr.net` is needed to load Pyodide 0.27.7. Loading has a 60-second deadline and retry button; execution has a five-second watchdog that terminates the worker. Background-tab throttling or device overload can delay browser timers.

Code is limited to 20,000 characters, stdout/stderr to 16,000 characters each, and exception details to 4,000. Truncation is labeled and cannot pass. Timeout output uses periodic snapshots and may miss its final buffered fragment. Common worker networking and persistent-storage APIs are disabled after loading, but these are best-effort restrictions, not a hardened sandbox against hostile Python/JavaScript interoperability.

The round two task uses the same randomized, four-column `input.csv` for every candidate. The first five records appear above the editor. The file is preloaded in each fresh worker and can also be downloaded from the task. Expand **Help with saving CSV files** to see separate examples for Python’s `csv` module and pandas. Candidates read the input, group the records and calculate counts themselves. The browser loads pandas from the Pyodide CDN before the five-second execution timer starts. This can increase startup time. Close output files before returning.

Write three UTF-8 files with the original A,B,C,D header. Put rows with any blank or whitespace-only field in `empty.csv` first. Of the remaining rows, those with digits only in all four fields belong in `numbers.csv`, and everything else belongs in `characters.csv`. Print the counts in numbers, characters, empty order without labels, excluding headers. The grader accepts whitespace or commas between counts. It compares complete records, including duplicates, regardless of row order. Each file is limited to 16,000 bytes. Captured CSVs are included in the JSON and TXT reports and available as individual downloads. An exception, timeout or truncated output cannot pass.

Client-generated evidence can be manipulated; browser restrictions and reports are not tamper-proof. Refreshes/new sessions are not protected by durable attempt restrictions.

## Privacy and limitations

Code, output, names and evaluation results pass through the server and stay in memory for interviewer review/download. The app does not email them or write them to databases, files, browser persistent storage, analytics or application logs. No submissions use `st.cache_data`. The interviewer may retain downloaded files.

Reports disappear on server restart or resource-cache clearing. Incomplete submissions can be lost if the browser disconnects before delivery. Reports remain in memory for the process lifetime and grow with usage; this app is intended for a few candidates. Download what you need and restart between interview groups.

Presence uses a thread-safe registry and a five-second Streamlit fragment heartbeat. Closed/disconnected sessions may remain visible for up to 30 seconds. Leave removes presence immediately; identical names have different session UUIDs. Presence and reports support one server process only; multiple replicas would need shared infrastructure.

## Verification

```sh
source .venv/bin/activate
pip install -r requirements-dev.txt
python -m pytest -q
```

Optional editor development/tests only (requires Node.js 22 LTS, unnecessary to run the app):

```sh
cd components/python_editor/frontend
npm ci
npm test
npm run build
npx playwright install chromium
npm run test:browser
```

For the optional full-app browser test, start a separate local instance configured with `ROOM_ACCESS_CODE=test-room-code` and `REPORT_PASSWORD=test-report-password`, then run `APP_URL=http://127.0.0.1:8501 npm run test:browser`. Browser tests use fabricated candidate data only.
