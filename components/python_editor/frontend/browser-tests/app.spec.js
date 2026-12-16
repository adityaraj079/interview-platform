import {test, expect} from '@playwright/test';
test('reports are shared, password-gated, downloadable, and survive candidate departure', async ({page, browser}) => {
  test.skip(!process.env.APP_URL, 'Set APP_URL to a running Streamlit instance.');
  const reviewerContext = await browser.newContext();
  const reviewer = await reviewerContext.newPage();
  await reviewer.goto(process.env.APP_URL);
  await reviewer.getByText('Interviewer reports', {exact:true}).click();
  await reviewer.getByLabel('Report password').fill('wrong-password');
  await reviewer.getByRole('button', {name:'Unlock reports'}).click();
  await expect(reviewer.getByText('Incorrect report password or reports access is not configured.')).toBeVisible();
  await expect(reviewer.getByText('Download all reports (JSON)', {exact:true})).toHaveCount(0);

  await page.goto(process.env.APP_URL);
  await page.getByLabel('Candidate name').fill('Browser test candidate');
  await page.getByLabel('Shared room access code').fill(process.env.E2E_ROOM_CODE || 'test-room-code');
  await page.getByText('I acknowledge the privacy notice.').click();
  await page.getByRole('button', {name:'Join room'}).click();
  await expect(page.getByText('Connected now: Browser test candidate')).toBeVisible();
  await expect(page.getByText('input.csv · First 5 records', {exact:true})).toBeVisible();
  await expect(page.locator('[data-testid="stDataFrame"]')).toBeVisible();
  await expect(page.getByText('Example output', {exact:true})).toBeVisible();
  await expect(page.getByText('40 35 25', {exact:true})).toBeVisible();
  const frame = page.frameLocator('iframe[title="components.python_editor.private_python_editor"]');
  await expect(frame.locator('#runtime')).toHaveText('Python ready', {timeout:90000});
  const help = page.getByText('Help with saving CSV files', {exact:true});
  const csvTab = page.getByRole('tab', {name:'Python csv'});
  await expect(csvTab).toBeHidden();
  await help.click();
  await expect(csvTab).toBeVisible();
  const example = page.locator('[data-testid="stExpander"] pre:visible');
  const csvSource = await example.innerText();
  await page.getByRole('tab', {name:'pandas'}).click();
  await expect(example).toContainText('numbers.to_csv');
  const pandasSource = await example.innerText();
  for (const snippet of [csvSource, pandasSource]) {
    expect(snippet).not.toMatch(/input\.csv|read_csv|csv\.reader|len\(/);
  }
  await help.click();
  const counts = '\nprint(len(numbers), len(characters), len(empty))';
  const solution = `import csv
with open("input.csv", newline="") as file:
    reader = csv.reader(file)
    header = next(reader)
    rows = list(reader)
numbers, characters, empty = [], [], []
for row in rows:
    target = empty if "" in row else numbers if all(x.isdigit() for x in row) else characters
    target.append(row)
` + csvSource + counts;
  await frame.locator('.cm-content').fill(solution);
  await frame.locator('#run').click();
  await expect(frame.locator('#grading')).toContainText('Output check passed', {timeout:15000});
  await expect(frame.locator('#files a')).toHaveCount(3);
  await expect(frame.locator('#stdout')).toHaveText('28 39 33');
  await frame.locator('.cm-content').fill('print("edited")');
  await expect(frame.locator('#runtime')).toHaveText('Python ready', {timeout:90000});
  await expect(frame.locator('#run')).toBeEnabled();
  await expect(frame.locator('#allowance')).toHaveText('Runs remaining: 99');
  const pandasSolution = `import pandas as pd
df = pd.read_csv("input.csv", dtype=str, keep_default_na=False)
missing = df.eq("").any(axis=1)
numeric = df.apply(lambda col: col.str.isdigit()).all(axis=1)
numbers = df[numeric]
characters = df[~missing & ~numeric]
empty = df[missing]
` + pandasSource + counts;
  await frame.locator('.cm-content').fill(pandasSolution);
  await frame.locator('#run').click();
  await expect(frame.locator('#allowance')).toHaveText('Runs remaining: 98');
  await expect(frame.locator('#grading')).toContainText('Output check passed', {timeout:15000});
  await expect(frame.locator('#files a')).toHaveCount(3);
  await frame.locator('.cm-content').fill('');
  await expect(frame.locator('#stdout')).toBeEmpty();
  await page.getByRole('button', {name:'Leave room'}).click();
  await expect(page.getByLabel('Candidate name')).toBeVisible();

  await reviewer.getByLabel('Report password').fill(process.env.E2E_REPORT_PASSWORD || 'test-report-password');
  await reviewer.getByRole('button', {name:'Unlock reports'}).click();
  await expect(reviewer.getByText('2 completed execution(s)', {exact:true})).toBeVisible();
  for (const attempt of [1, 2]) {
    const panel = reviewer.locator('[data-testid="stExpander"]').filter({hasText: 'Browser test candidate · Attempt ' + attempt});
    await panel.locator('summary').click();
    for (const file of ['numbers', 'characters', 'empty']) {
      await expect(panel.getByText('Download ' + file + '.csv', {exact:true})).toBeVisible();
    }
  }
  const downloadPromise = reviewer.waitForEvent('download');
  await reviewer.getByText('Download all reports (JSON)', {exact:true}).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toBe('interview-reports.json');
  await reviewer.getByRole('button', {name:'Lock reports'}).click();
  await expect(reviewer.getByLabel('Report password')).toBeVisible();
  await expect(reviewer.getByText('Download all reports (JSON)', {exact:true})).toHaveCount(0);
  await reviewerContext.close();
});
