// Playwright test of the scenario runner page of the console that `dkoi serve` ships at /ui (since 1.6).
//   uv run dkoi serve tests/fixtures/scenario-runner --host 127.0.0.1 --port 8001 &
//   DKOI_URL=http://127.0.0.1:8001 node scripts/scenario-runner.mjs
// It starts the overfill scenario, advances the manual clock, and expects the failed assertion with its
// trace link; then it sticks a field with a fault button and expects the fault in the list.
import { chromium } from 'playwright';

const base = (process.env.DKOI_URL ?? 'http://127.0.0.1:8001').replace(/\/$/, '');
const executablePath = process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH || undefined;

const browser = await chromium.launch({ headless: true, executablePath, args: ['--no-sandbox'] });
const problems = [];
try {
	const page = await browser.newPage();
	page.on('pageerror', (error) => problems.push(`page error: ${error.message}`));
	page.on('response', (response) => {
		if (response.status() >= 400) problems.push(`${response.status()} ${response.url()}`);
	});

	// a reset returns the devices to their state before the first scenario, so the test can run again
	await page.request.post(`${base}/scenarios/reset`);
	await page.goto(`${base}/ui/console/scenarios`, { waitUntil: 'networkidle' });
	await page.getByLabel('Scenario', { exact: true }).selectOption('overfill');
	await page.getByRole('button', { name: 'Start scenario' }).click();
	await page.getByTestId('active-scenario').filter({ hasText: 'overfill' }).waitFor();

	await page.getByLabel('Advance by').fill('100s');
	await page.getByRole('button', { name: 'Advance clock' }).click();
	await page.getByTestId('scenario-seconds').filter({ hasText: '100.0s' }).waitFor();

	const failedAssertion = page.locator('[data-testid="assertion"][data-passed="false"]');
	await failedAssertion.waitFor();
	const text = await failedAssertion.innerText();
	if (!text.includes('assertion 1')) problems.push(`the failed assertion reads: ${text}`);
	const trace = failedAssertion.getByRole('link', { name: 'Trace' });
	const href = await trace.getAttribute('href');
	if (!href?.endsWith('/scenarios/trace/1')) problems.push(`the trace link is ${href}`);
	const response = await page.request.get(new URL(href, page.url()).toString());
	const ticks = (await response.text())
		.trim()
		.split('\n')
		.map((line) => JSON.parse(line).tick);
	if (!response.ok() || ticks[0] !== 20 || !ticks.includes(70)) {
		problems.push(
			`the trace holds ticks ${ticks[0]} to ${ticks.at(-1)}, status ${response.status()}`
		);
	}
	if ((await page.locator('[data-testid="assertion"][data-passed="true"]').count()) !== 1) {
		problems.push('the passed assertion is not listed');
	}
	const applied = await page.getByTestId('timeline').innerText();
	if ((applied.match(/applied/g) ?? []).length !== 2)
		problems.push(`the timeline reads: ${applied}`);

	await page.getByLabel('Field').selectOption('level');
	await page.getByRole('button', { name: 'Stick field' }).click();
	await page.getByTestId('faults').filter({ hasText: 'stuck on tank.level' }).waitFor();
} finally {
	await browser.close();
}

if (problems.length) {
	console.error(problems.join('\n'));
	process.exit(1);
}
console.log('scenario runner test passed');
