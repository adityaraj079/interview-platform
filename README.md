# Python Interview Room

A Python Streamlit app for small coding interviews. Candidates get private editors and results. The interviewer views and downloads all completed runs in a password-protected reports area. No email provider, database, Node installation, or npm build is needed. Optional durable GitHub backups require a GitHub access token stored only in Streamlit Secrets.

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

Cloud restart, reboot, sleep or redeployment clears the live reports list. Reports whose GitHub backup status is **Saved** remain in the private backup repository. Without backup configuration or a confirmed save, reports exist only in memory.

See the official [deployment guide](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app) and [secrets settings](https://docs.streamlit.io/deploy/streamlit-community-cloud/deploy-your-app/secrets-management).

## Conduct an interview

1. Candidates open the same running Streamlit instance, choose **Candidate room**, enter a name and the room code, and acknowledge the privacy notice.
2. Open the app in your own browser and choose **Interviewer reports** in the sidebar.
3. Enter the separate report password and click **Unlock reports**.
4. Click **Refresh reports** after candidates run their code. Expand a report to review it; download an individual TXT report or all reports as JSON.
5. Confirm each report shows **GitHub backup: Saved**, or download it before stopping/restarting the server. Use **Retry GitHub backup** if a save failed. Click **Lock reports** when finished viewing them.

Candidates on other computers need a reachable address for the same running app; their own `localhost` does not point to your computer. Use HTTPS for a remotely hosted room. Share the room code with candidates; keep the report password private. Reports are not included in the candidate view or sent to unauthenticated viewers. Names are self-reported, not verified identities.

The report password protects viewing and downloading within the app. Downloaded TXT/JSON files are **not encrypted or password-protected files**; anyone with those files can read them. Locking reports prevents further access through that app session but cannot revoke files already downloaded.

## Durable GitHub backups

Use a separate **private** repository for candidate reports so submissions are not public and backup commits do not redeploy the app.

1. Create a private repository such as `adityaraj079/interview-submissions`. Initialize it with a README so the `main` branch exists.
2. In GitHub **Settings → Developer settings → Personal access tokens → Fine-grained tokens**, create a token limited to that repository with **Contents: Read and write** permission. Note its expiration date. Do not grant access to unrelated repositories.
3. Add these settings alongside the existing room and report passwords in Streamlit **App settings → Secrets**:

```toml
GITHUB_BACKUP_REPO = "adityaraj079/interview-submissions"
GITHUB_BACKUP_BRANCH = "main"
GITHUB_BACKUP_TOKEN = "paste-your-fine-grained-token-here"
```

4. Save the settings and run a sample submission. Confirm **GitHub backup: Saved** and open the repository to verify the file. Only then rely on backups. Missing configuration is visibly flagged; it does not silently claim that reports are durable.

Each completed execution (including errors/timeouts) creates one JSON file at `submissions/YYYY-MM-DD/SESSION_ID/ATTEMPT_ID.json`. It contains the exact captured code, candidate name, stdout/stderr, errors, grading, duration and IDs. The server checks that the repository is private before every upload and refuses public destinations. Keep it private; anyone with repository access can read reports independently of the app's report password.

Uploads run serially in a server background worker, so candidate departure does not cancel queued uploads while the process is still alive. Status is **Saving**, **Saved**, **Failed**, or **Not configured**. Failed uploads can be retried from either the candidate page or the protected interviewer reports view, without rerunning code or changing the snapshot. A bounded queue limits pending uploads to 32; overflow reports remain in memory with a retry action. No automatic retry loop bypasses GitHub rate limits.

Unique attempt paths and exact-content comparisons prevent duplicate writes when a request succeeds but its acknowledgment is lost. Existing files with different contents are never overwritten. Token expiration, permissions, repository rules, network outages and GitHub rate limits can cause failures. Reports not marked **Saved** can still be lost if the server stops before backup completes.

To recover reports after deleting/restarting the Streamlit app, sign in to GitHub and open the private backup repository's `submissions` directory, then download/view the JSON files (or clone/download that repository). The app's live list is not automatically repopulated with historical backups. Deleting the Streamlit app does not delete the separate GitHub repository. Previously lost submissions from before this feature cannot be recovered.

Report contents persist in Git history. Deleting a file in a later commit does not erase historical copies. Do not publish this repository or commit your token. GitHub backup credentials are never passed to the browser component or included in reports. The pre-join notice discloses this storage to candidates.

See [GitHub's file API and required token permissions](https://docs.github.com/en/rest/repos/contents#create-or-update-file-contents).

## Runs and reports

The editor starts empty. Function suggestions remain visible (and can be opened with Ctrl+Space), but Enter/Tab do not accept them; click a suggestion to insert it explicitly. Brackets and quotes are not automatically closed. Each candidate gets two runs until they delete all editor content (whitespace is ignored). Ordinary edits do not restore the allowance. Success, wrong output, syntax/runtime errors and timeouts consume one run. Loading failures before execution do not. The editor is locked during execution. Clearing it restores the allowance to two and clears the displayed result without altering any captured report. Attempt numbers keep increasing within the session.

Each report includes the candidate name, session and attempt IDs, attempt number, UTC server-receipt timestamp, task number, exact executed code, stdout, stderr, exception, expected/actual output, evaluation, execution duration and truncation status. Reports from different candidate sessions are collected in a locked process-local memory store; repeated component events do not duplicate them. They survive candidate departures, editor resets and browser disconnections once received by the server.

## Execution and assessment

Python runs once in a fresh Pyodide Web Worker in the browser, never on the Streamlit server. Modern browsers need WebAssembly, JavaScript and Web Workers. Internet access to `cdn.jsdelivr.net` is needed to load Pyodide 0.27.7. Loading has a 60-second deadline and retry button; execution has a five-second watchdog that terminates the worker. Background-tab throttling or device overload can delay browser timers.

Code is limited to 20,000 characters, stdout/stderr to 16,000 characters each, and exception details to 4,000. Truncation is labeled and cannot pass. Timeout output uses periodic snapshots and may miss its final buffered fragment. Common worker networking and persistent-storage APIs are disabled after loading, but these are best-effort restrictions, not a hardened sandbox against hostile Python/JavaScript interoperability.

The Python backend checks `stdout.strip().casefold() == "prime"`. Extra text fails; exceptions take precedence. Expected output appears after execution. No function signature or hidden tests are required. Hardcoded `print("Prime")` passes, so every result/report says **Algorithm requires interviewer review**. Client-generated evidence can be manipulated; browser restrictions and reports are not tamper-proof. Refreshes/new sessions are not protected by durable attempt restrictions.

## Privacy and limitations

Code, output, names and evaluation results pass through the server. They stay in memory for review/download and, when configured, are copied to files in a private GitHub repository. The app does not email them or write them to local server files, databases, browser persistent storage, analytics or application logs. No submissions use `st.cache_data`. GitHub, repository collaborators and the interviewer may retain copies.

The live reports list disappears on server restart or resource-cache clearing; confirmed GitHub backups survive. Incomplete submissions can be lost if the browser disconnects before delivery or the server stops before upload succeeds. Reports remain in memory for the process lifetime and grow with usage; this app is intended for a few candidates. Confirm backups or download what you need before restarting between interview groups.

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

GitHub backup tests use a fake HTTP provider: exact snapshots, duplicate requests, private-repository enforcement, failed saves/retries, lost acknowledgments, conflicting files, missing settings and separate candidate attempts are covered. No real candidate data is uploaded during tests.
