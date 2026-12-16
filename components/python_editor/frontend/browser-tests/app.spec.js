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
  const solution = `import csv
with open("input.csv") as f:
    reader = csv.reader(f)
    header = next(reader)
    groups = [[], [], []]
    for row in reader:
        index = 2 if "" in row else 0 if all(x.isdigit() for x in row) else 1
        groups[index].append(row)
for name, rows in zip(["numbers", "characters", "empty"], groups):
    with open(name + ".csv", "w", newline="") as f:
        csv.writer(f).writerows([header] + rows)
print(*map(len, groups))`;
  await frame.locator('.cm-content').fill(solution);
  await frame.locator('#run').click();
  await expect(frame.locator('#grading')).toContainText('Output check passed', {timeout:15000});
  await expect(frame.locator('#files a')).toHaveCount(3);
  await expect(frame.locator('#stdout')).toHaveText('28 39 33');
  await frame.locator('.cm-content').fill('print("edited")');
  await expect(frame.locator('#runtime')).toHaveText('Python ready', {timeout:90000});
  await expect(frame.locator('#run')).toBeEnabled();
  await expect(frame.locator('#allowance')).toHaveText('Runs remaining: 9');
  await frame.locator('.cm-content').fill('');
  await expect(frame.locator('#stdout')).toBeEmpty();
  await page.getByRole('button', {name:'Leave room'}).click();
  await expect(page.getByLabel('Candidate name')).toBeVisible();

  await reviewer.getByLabel('Report password').fill(process.env.E2E_REPORT_PASSWORD || 'test-report-password');
  await reviewer.getByRole('button', {name:'Unlock reports'}).click();
  await expect(reviewer.getByText('1 completed execution(s)', {exact:true})).toBeVisible();
  await reviewer.getByText(/Browser test candidate · Attempt 1/).click();
  await expect(reviewer.getByText('Download numbers.csv', {exact:true})).toBeVisible();
  await expect(reviewer.getByText('Download empty.csv', {exact:true})).toBeVisible();
  const downloadPromise = reviewer.waitForEvent('download');
  await reviewer.getByText('Download all reports (JSON)', {exact:true}).click();
  const download = await downloadPromise;
  expect(download.suggestedFilename()).toBe('interview-reports.json');
  await reviewer.getByRole('button', {name:'Lock reports'}).click();
  await expect(reviewer.getByLabel('Report password')).toBeVisible();
  await expect(reviewer.getByText('Download all reports (JSON)', {exact:true})).toHaveCount(0);
  await reviewerContext.close();
});
