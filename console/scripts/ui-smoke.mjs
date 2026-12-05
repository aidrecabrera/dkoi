// Smoke test of the console that `dkoi serve` ships at /ui (since 1.5).
//   DKOI_URL=http://127.0.0.1:8000 node scripts/ui-smoke.mjs
// It opens the dashboard, follows a device link, and fails on any failed API call or page error.
import { chromium } from 'playwright';

const base = (process.env.DKOI_URL ?? 'http://127.0.0.1:8000').replace(/\/$/, '');
const executablePath = process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH || undefined;
// DKOI_SMOKE_DEMO=1 checks a demo build: its mock devices, and the demo label on every page
const demo = process.env.DKOI_SMOKE_DEMO === '1';
const device = process.env.DKOI_SMOKE_DEVICE ?? (demo ? 'demo_pump_01' : 'industrial_pump_01');
// the console titles a device by its id with spaces, such as Industrial Pump 01
const title = new RegExp(device.replace(/_/g, '[ _]'), 'i');

const browser = await chromium.launch({ headless: true, executablePath, args: ['--no-sandbox'] });
const problems = [];
try {
	const page = await browser.newPage();
	page.on('pageerror', (error) => problems.push(`page error: ${error.message}`));
	page.on('response', (response) => {
		if (response.status() >= 400) problems.push(`${response.status()} ${response.url()}`);
	});

	await page.goto(`${base}/ui/`, { waitUntil: 'networkidle' });
	await page.getByText('Devices', { exact: false }).first().waitFor({ timeout: 15_000 });
	await expectDemoLabel(page);

	const link = page.locator(`a[href="/ui/devices/${device}"]`).first();
	await link.waitFor({ timeout: 15_000 });
	await link.click();
	await page.waitForURL(`**/ui/devices/${device}`);
	await page.getByText(title).first().waitFor({ timeout: 15_000 });
	await expectDemoLabel(page);

	// a reload on a console route must load the app, not the REST API
	await page.reload({ waitUntil: 'networkidle' });
	await page.getByText(title).first().waitFor({ timeout: 15_000 });
} finally {
	await browser.close();
}
async function expectDemoLabel(page) {
	const count = await page.getByTestId('demo-label').count();
	if (demo && count !== 1) problems.push(`no demo label on ${page.url()}`);
	if (!demo && count !== 0) problems.push(`a demo label on ${page.url()} of a real server`);
}

if (problems.length) {
	console.error(problems.join('\n'));
	process.exit(1);
}
console.log('console smoke test passed');
