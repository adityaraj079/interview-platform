import {test, expect} from '@playwright/test';
async function boot(page) {
  await page.goto('http://127.0.0.1:5173');
  await page.evaluate(() => {
    window.reports = [];
    window.addEventListener('message', e => {
      if (e.data.type === 'streamlit:setComponentValue') window.reports.push(e.data.value);
    });
    window.postMessage({type:'streamlit:render', args:{session_id:'test', acknowledged:[], results:{}}}, '*');
  });
  await expect(page.locator('#runtime')).toHaveText('Python ready', {timeout:90000});
}
async function code(page, text) {
  await page.locator('.cm-content').fill(text);
}
test('real Pyodide worker: snapshot, rerun stability, resets, errors, timeout', async ({page}) => {
  await boot(page);
  await expect(page.locator('#run')).toBeDisabled();
  await code(page, 'print("Prime")'); await page.locator('#run').click();
  await expect(page.locator('#status')).toContainText('Execution completed');
  await expect(page.locator('#stdout')).toHaveText('Prime');
  await code(page, 'print("ordinary edit")');
  await expect(page.locator('#runtime')).toHaveText('Python ready', {timeout:90000});
  await expect(page.locator('#run')).toBeEnabled();
  await expect(page.locator('#allowance')).toHaveText('Runs remaining: 1');
  const first = await page.evaluate(() => window.reports[0].reports[0]);
  expect(first.code).toBe('print("Prime")');
  await page.evaluate(id => window.postMessage({type:'streamlit:render', args:{session_id:'test', acknowledged:[id], results:{[id]:'Output check passed'}}}, '*'), first.attempt_id);
  await expect(page.locator('#grading')).toContainText('Output check passed');
  expect(await page.evaluate(() => window.reports.length)).toBe(1);

  await code(page, 'print("Prime")\nraise ValueError("bad")'); await page.locator('#run').click();
  await expect(page.locator('#status')).toContainText('Error');
  await expect(page.locator('#stderr')).toContainText('ValueError');
  await code(page, 'print("edited after two runs")');
  await expect(page.locator('#run')).toBeDisabled();
  await expect(page.locator('#allowance')).toHaveText('Runs remaining: 0');
  await code(page, ''); await expect(page.locator('#runtime')).toHaveText('Python ready', {timeout:90000});
  await code(page, 'while True: pass'); await page.locator('#run').click();
  await expect(page.locator('.cm-content')).toHaveAttribute('contenteditable', 'false');
  await expect(page.locator('#status')).toContainText('Timed out', {timeout:10000});
  expect(await page.evaluate(() => window.reports.at(-1).reports.at(-1).attempt_number)).toBe(3);
});
test('load failure does not consume run', async ({page}) => {
  await page.route('https://cdn.jsdelivr.net/**', route => route.abort());
  await page.goto('http://127.0.0.1:5173');
  await page.evaluate(() => window.postMessage({type:'streamlit:render', args:{session_id:'failure'}}, '*'));
  await expect(page.locator('#runtime')).toContainText('loading failed');
  await expect(page.locator('#allowance')).toHaveText('Runs remaining: 2');
});
test('syntax errors, exact stream capture, output truncation and fresh globals', async ({page}) => {
  await boot(page);
  for (const [source, status] of [
    ['secret_value = 42\nprint("Not prime", end="")', 'success'],
    ['print(secret_value)', 'error'],
    ['if :', 'error'],
    ['print("x" * 17000)', 'success'],
  ]) {
    await code(page, source); await page.locator('#run').click();
    await expect(page.locator('#status')).not.toHaveText('Running…');
    const r = await page.evaluate(() => window.reports.at(-1).reports.at(-1));
    expect(r.status).toBe(status);
    if (source.startsWith('secret')) expect(r.stdout).toBe('Not prime');
    if (source === 'print(secret_value)') expect(r.exception).toContain('NameError');
    if (source === 'if :') expect(r.exception).toContain('SyntaxError');
    if (source.includes('17000')) {expect(r.stdout.length).toBe(16000); expect(r.truncated).toBe(true);}
    await code(page, '');
    await expect(page.locator('#runtime')).toHaveText('Python ready', {timeout:90000});
  }
});
