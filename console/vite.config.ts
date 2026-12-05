import { fileURLToPath } from 'node:url';
import tailwindcss from '@tailwindcss/vite';
import { defineConfig } from 'vitest/config';
import { playwright } from '@vitest/browser-playwright';
import autoAdapter from '@sveltejs/adapter-auto';
import staticAdapter from '@sveltejs/adapter-static';
import { sveltekit } from '@sveltejs/kit/vite';

export default defineConfig({
	// the /ui build leaves the demo data out (since 1.6)
	resolve:
		process.env.DKOI_UI && process.env.VITE_DKOI_DEMO_MODE !== 'true'
			? {
					alias: [
						{
							find: /^#lib\/mock\/dkoi\.js$/,
							replacement: fileURLToPath(new URL('./src/lib/mock/disabled.ts', import.meta.url))
						}
					]
				}
			: {},
	plugins: [
		tailwindcss(),
		sveltekit({
			// DKOI_UI=1 builds the console that `dkoi serve` ships at /ui (since 1.5): a static
			// single-page app under the base path /ui, written into the Python package
			adapter: process.env.DKOI_UI
				? staticAdapter({
						pages: '../src/dkoi/ui',
						assets: '../src/dkoi/ui',
						fallback: 'index.html'
					})
				: autoAdapter(),
			paths: { base: process.env.DKOI_UI ? '/ui' : '' },
			compilerOptions: {
				// Force runes mode for the project, except for libraries. Can be removed in svelte 6.
				runes: ({ filename }) =>
					filename.split(/[/\\]/).includes('node_modules') ? undefined : true
			}
		})
	],
	test: {
		expect: { requireAssertions: true },
		projects: [
			{
				extends: './vite.config.ts',
				test: {
					name: 'client',
					browser: {
						enabled: true,
						provider: playwright(),
						instances: [{ browser: 'chromium', headless: true }]
					},
					include: ['src/**/*.svelte.{test,spec}.{js,ts}'],
					exclude: ['src/lib/server/**']
				}
			},

			{
				extends: './vite.config.ts',
				test: {
					name: 'server',
					environment: 'node',
					include: ['src/**/*.{test,spec}.{js,ts}'],
					exclude: ['src/**/*.svelte.{test,spec}.{js,ts}']
				}
			}
		]
	}
});
