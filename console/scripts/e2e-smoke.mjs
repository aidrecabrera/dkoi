import { chromium } from 'playwright';
import { mkdtemp, rm } from 'node:fs/promises';
import { tmpdir } from 'node:os';
import { join } from 'node:path';
import { execFile, spawn } from 'node:child_process';
import { promisify } from 'node:util';

const consoleUrl = process.env.CONSOLE_URL ?? 'http://127.0.0.1:5174/console';
const apiUrl = process.env.VITE_API_BASE_URL ?? 'http://127.0.0.1:8000';
const executablePath = process.env.PLAYWRIGHT_CHROMIUM_EXECUTABLE_PATH ?? chromium.executablePath();
const execFileAsync = promisify(execFile);

if (process.env.DKOI_E2E_MODE === 'playwright') {
	await runPlaywrightSmoke();
} else {
	await runDumpSmoke();
}

async function runPlaywrightSmoke() {
	const { browser, cleanup } = await openBrowser();
	const page = await browser.newPage();
	try {
		await page.goto(consoleUrl, { waitUntil: 'networkidle' });

		await expectText(page, 'Devices');
		await expectText(page, 'Protocol Trace');
		await expectText(page, 'Scenario');

		await page.locator('a[href="/devices/industrial_pump_01"]').click();
		await page.waitForURL('**/devices/industrial_pump_01');
		await expectText(page, 'Industrial Pump 01');
		await expectText(page, 'Device Metadata');

		await page.getByText('OFF', { exact: true }).click();
		await expectText(page, 'Command accepted');
	} finally {
		await browser.close();
		await cleanup();
	}
}

async function expectText(page, text) {
	await page.getByText(text, { exact: false }).first().waitFor({ timeout: 10_000 });
}

async function openBrowser() {
	try {
		const browser = await chromium.launch({
			headless: true,
			executablePath
		});
		return { browser, cleanup: async () => {} };
	} catch {
		return openBrowserOverCdp();
	}
}

async function openBrowserOverCdp() {
	const profileDir = await mkdtemp(join(tmpdir(), 'dkoi-console-e2e-'));
	const port = Number(process.env.DKOI_E2E_CDP_PORT ?? 9223);
	const chrome = spawn(
		executablePath,
		[
			'--headless=new',
			'--disable-gpu',
			'--no-sandbox',
			`--remote-debugging-port=${port}`,
			`--user-data-dir=${profileDir}`,
			'about:blank'
		],
		{ stdio: 'ignore' }
	);

	try {
		await waitForCdp(port);
		const browser = await chromium.connectOverCDP(`http://127.0.0.1:${port}`);
		return {
			browser,
			cleanup: async () => {
				chrome.kill();
				await rm(profileDir, { recursive: true, force: true });
			}
		};
	} catch (error) {
		chrome.kill();
		await rm(profileDir, { recursive: true, force: true });
		throw error;
	}
}

async function waitForCdp(port) {
	const deadline = Date.now() + 10_000;
	while (Date.now() < deadline) {
		try {
			const response = await fetch(`http://127.0.0.1:${port}/json/version`);
			if (response.ok) return;
		} catch {
			// Retry until Chrome exposes CDP.
		}
		await new Promise((resolve) => setTimeout(resolve, 100));
	}
	throw new Error(`Chrome CDP did not become available on port ${port}.`);
}

async function runDumpSmoke() {
	const dashboard = await readRenderedPage(consoleUrl);
	assertIncludes(dashboard, 'Devices');
	assertIncludes(dashboard, 'Protocol Trace');
	assertIncludes(dashboard, 'Scenario');

	const device = await readRenderedPage(`${new URL(consoleUrl).origin}/devices/industrial_pump_01`);
	assertIncludes(device, 'Industrial Pump 01');
	assertIncludes(device, 'Device Metadata');

	const response = await fetch(`${apiUrl}/devices/industrial_pump_01/controls/compressor_state`, {
		method: 'POST',
		headers: { 'content-type': 'application/json' },
		body: JSON.stringify({ value: 'OFF' })
	});
	if (!response.ok) {
		throw new Error(`Control POST failed with ${response.status} ${response.statusText}.`);
	}
	const ack = await response.json();
	if (ack.ok !== true) {
		throw new Error(`Control POST returned an unexpected acknowledgment: ${JSON.stringify(ack)}.`);
	}
}

async function readRenderedPage(url) {
	try {
		return await dumpDom(url);
	} catch {
		const response = await fetch(url);
		if (!response.ok) {
			throw new Error(`Console page ${url} returned ${response.status} ${response.statusText}.`);
		}
		return response.text();
	}
}

async function dumpDom(url) {
	let lastError;
	for (let attempt = 0; attempt < 3; attempt += 1) {
		try {
			const { stdout } = await execFileAsync(executablePath, [
				'--headless',
				'--disable-gpu',
				'--no-sandbox',
				'--virtual-time-budget=3000',
				'--dump-dom',
				url
			]);
			return stdout;
		} catch (error) {
			lastError = error;
			await new Promise((resolve) => setTimeout(resolve, 500));
		}
	}
	throw lastError;
}

function assertIncludes(text, expected) {
	if (!text.includes(expected)) {
		throw new Error(`Expected output to include "${expected}".`);
	}
}
