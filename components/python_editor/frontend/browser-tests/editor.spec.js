import {test, expect} from '@playwright/test';
async function boot(page) {
  await page.goto('http://127.0.0.1:5173');
  await page.evaluate(() => {
    window.reports = [];
    window.addEventListener('message', e => {
      if (e.data.type === 'streamlit:setComponentValue') window.reports.push(e.data.value);
    });
    window.postMessage({type:'streamlit:render', args:{session_id:'test', input_csv:'A,B,C,D\n1,2,3,4\n', filenames:['numbers.csv','characters.csv','empty.csv'], acknowledged:[], results:{}}}, '*');
  });
  await expect(page.locator('#runtime')).toHaveText('Python ready', {timeout:90000});
}
async function code(page, text) {
  await page.locator('.cm-content').fill(text);
}
test('real Pyodide worker: snapshot, rerun stability, resets, errors, timeout', async ({page}) => {
  await boot(page);
  await expect(page.locator('#run')).toBeDisabled();
  await code(page, 'print("sample")'); await page.locator('#run').click();
  await expect(page.locator('#status')).toContainText('Execution completed');
  await expect(page.locator('#stdout')).toHaveText('sample');
  await code(page, 'print("ordinary edit")');
  await expect(page.locator('#runtime')).toHaveText('Python ready', {timeout:90000});
  await expect(page.locator('#run')).toBeEnabled();
  await expect(page.locator('#allowance')).toHaveText('Runs remaining: 99');
  const first = await page.evaluate(() => window.reports[0].reports[0]);
  expect(first.code).toBe('print("sample")');
  await page.evaluate(id => window.postMessage({type:'streamlit:render', args:{session_id:'test', acknowledged:[id], results:{[id]:{verdict:'Output check passed',expected:'1 0 0'}}}}, '*'), first.attempt_id);
  await expect(page.locator('#grading')).toContainText('Output check passed');
  expect(await page.evaluate(() => window.reports.length)).toBe(1);

  await code(page, 'print("sample")\nraise ValueError("bad")'); await page.locator('#run').click();
  await expect(page.locator('#status')).toContainText('Error');
  await expect(page.locator('#stderr')).toContainText('ValueError');
  await code(page, 'print("edited after two runs")');
  await expect(page.locator('#allowance')).toHaveText('Runs remaining: 98');
  await code(page, ''); await expect(page.locator('#runtime')).toHaveText('Python ready', {timeout:90000});
  await expect(page.locator('#allowance')).toHaveText('Runs remaining: 100');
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
  await expect(page.locator('#allowance')).toHaveText('Runs remaining: 100');
});
test('syntax errors, exact stream capture, output truncation and fresh globals', async ({page}) => {
  await boot(page);
  for (const [source, status] of [
    ['secret_value = 42\nprint("example", end="")', 'success'],
    ['print(secret_value)', 'error'],
    ['if :', 'error'],
    ['print("x" * 17000)', 'success'],
  ]) {
    await code(page, source); await page.locator('#run').click();
    await expect(page.locator('#status')).not.toHaveText('Running…');
    const r = await page.evaluate(() => window.reports.at(-1).reports.at(-1));
    expect(r.status).toBe(status);
    if (source.startsWith('secret')) expect(r.stdout).toBe('example');
    if (source === 'print(secret_value)') expect(r.exception).toContain('NameError');
    if (source === 'if :') expect(r.exception).toContain('SyntaxError');
    if (source.includes('17000')) {expect(r.stdout.length).toBe(16000); expect(r.truncated).toBe(true);}
    await code(page, '');
    await expect(page.locator('#runtime')).toHaveText('Python ready', {timeout:90000});
  }
});

test('Python and CSV completions, paired punctuation and indentation', async ({page}) => {
  await page.goto('http://127.0.0.1:5173');
  const editor = page.locator('.cm-content');
  await editor.click();
  await page.keyboard.type('pri');
  await expect(page.getByRole('option', {name:'print', exact:true})).toBeVisible();
  await page.keyboard.press('Enter');
  await expect(editor).toHaveText('print');
  await page.keyboard.type('("');
  await expect(editor).toHaveText('print("")');
  await editor.fill('');
  await page.keyboard.type('csv.rea');
  await expect(page.getByRole('option', {name:'reader', exact:true})).toBeVisible();
  await page.keyboard.press('Tab');
  await expect(editor).toHaveText('csv.reader');
  await editor.fill('if True:');
  await page.keyboard.press('End');
  await page.keyboard.press('Enter');
  await page.keyboard.type('x');
  expect(await editor.locator('.cm-line').last().textContent()).toBe('    x');
});
