<script lang="ts">
	import { asset, resolve } from '$app/paths';
	/* eslint svelte/no-navigation-without-resolve: "off" */

	import '@fontsource-variable/google-sans-flex';
	import '@fontsource-variable/work-sans';
	import { Tooltip } from 'bits-ui';
	import { themeStore } from '#lib/stores/theme.svelte.js';
	import { DKOI_DEMO_MODE } from '#lib/config.js';
	import '../app.css';

	let { children } = $props();
</script>

<Tooltip.Provider delayDuration={200} skipDelayDuration={100}>
	<div class="flex min-h-dvh flex-col bg-bg-app text-fg-primary">
		{#if DKOI_DEMO_MODE}
			<div
				role="status"
				data-testid="demo-label"
				class="sticky top-0 z-[110] bg-amber-300 px-4 py-1 text-center text-sm font-semibold text-black"
			>
				Demo data: these devices are mock data, not a dkoi server
			</div>
		{/if}
		<div class="fixed right-6 bottom-6 z-[100] flex flex-col gap-3 md:top-6 md:bottom-auto">
			<button
				onclick={() => themeStore.toggle()}
				class="group duration-normal flex h-11 w-11 items-center justify-center rounded-xl border border-border bg-bg-surface/80 shadow-sm backdrop-blur-md transition-all hover:scale-[1.02] hover:bg-bg-hover/80 focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg-app focus-visible:outline-none active:scale-95"
				aria-label="Switch to {themeStore.current === 'light' ? 'dark' : 'light'} theme"
			>
				{#if themeStore.current === 'light'}
					<svg
						class="h-[18px] w-[18px] text-fg-muted transition-colors group-hover:text-fg-secondary"
						xmlns="http://www.w3.org/2000/svg"
						viewBox="0 0 24 24"
						fill="none"
						stroke="currentColor"
						stroke-width="2"
						stroke-linecap="round"
						stroke-linejoin="round"
					>
						<path d="M21 12.79A9 9 0 1 1 11.21 3 7 7 0 0 0 21 12.79z" />
					</svg>
				{:else}
					<svg
						class="h-[18px] w-[18px] text-fg-muted transition-colors group-hover:text-fg-secondary"
						xmlns="http://www.w3.org/2000/svg"
						viewBox="0 0 24 24"
						fill="none"
						stroke="currentColor"
						stroke-width="2"
						stroke-linecap="round"
						stroke-linejoin="round"
					>
						<circle cx="12" cy="12" r="5" />
						<line x1="12" y1="1" x2="12" y2="3" />
						<line x1="12" y1="21" x2="12" y2="23" />
						<line x1="4.22" y1="4.22" x2="5.64" y2="5.64" />
						<line x1="18.36" y1="18.36" x2="19.78" y2="19.78" />
						<line x1="1" y1="12" x2="3" y2="12" />
						<line x1="21" y1="12" x2="23" y2="12" />
						<line x1="4.22" y1="19.78" x2="5.64" y2="18.36" />
						<line x1="18.36" y1="5.64" x2="19.78" y2="4.22" />
					</svg>
				{/if}
			</button>

			<a
				href={resolve('/')}
				class="group duration-normal flex h-11 w-11 items-center justify-center rounded-xl border border-border bg-bg-surface/80 shadow-sm backdrop-blur-md transition-all hover:scale-[1.02] hover:bg-bg-hover/80 focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg-app focus-visible:outline-none active:scale-95"
				aria-label="Home Dashboard"
			>
				<img
					src={asset('favicon-32x32.png')}
					alt="Dkoi"
					class="duration-normal h-5 w-5 rounded-sm opacity-80 grayscale transition-all group-hover:opacity-100 group-hover:grayscale-0"
				/>
			</a>
		</div>

		<main class="mx-auto w-full max-w-[1280px] flex-1 px-4 pt-8 pb-32 sm:px-6 md:pt-10 md:pb-16">
			{@render children()}
		</main>

		<footer class="border-t border-border-subtle bg-bg-app py-8">
			<div
				class="mx-auto flex max-w-[1280px] flex-col items-center justify-between gap-6 px-6 md:flex-row md:gap-4"
			>
				<div class="flex items-center gap-3 opacity-60">
					<img src={asset('favicon-32x32.png')} alt="Dkoi Mark" class="h-4 w-4 grayscale" />
					<span class="text-caption-sm font-medium tracking-wide text-fg-muted">DKOI</span>
					<span class="text-caption-sm text-fg-disabled">
						&copy; {new Date().getFullYear()} Instrument
					</span>
				</div>
			</div>
		</footer>
	</div>
</Tooltip.Provider>
