<script lang="ts">
	import { asset, resolve } from '$app/paths';
	/* eslint svelte/no-navigation-without-resolve: "off" */

	import { browser } from '$app/env';
	import type { PageProps } from './$types';
	import DeviceCard from '#lib/components/widgets/DeviceCard.svelte';
	import HealthBar from '#lib/components/widgets/HealthBar.svelte';
	import AlertCard from '#lib/components/widgets/AlertCard.svelte';
	import { dkoi } from '#lib/dkoi/client.js';
	import { consoleFeatureMatrix, isConsoleFeatureEnabled } from '#lib/features/matrix.js';
	import { connection, eventStream } from '#lib/stores/index.js';
	import { eventStreamUrl, parseEventMessage } from '#lib/dkoi/websocket.js';

	let { data }: PageProps = $props();

	let searchQuery = $state('');
	let statusFilter = $state<'all' | 'online' | 'alerts' | 'offline'>('all');
	let isLoading = $state(true);
	let scenarioDocument = $state<typeof data.scenarios | null>(null);
	let selectedScenario = $state('');
	let scenarioPending = $state(false);
	let scenarioError = $state<string | null>(null);

	const alertDeviceIds = $derived(new Set(data.alerts.map((a) => a.deviceId)));

	const filteredDevices = $derived.by(() => {
		let devices = data.devices;

		if (statusFilter === 'online') {
			devices = devices.filter((d) => d.online);
		} else if (statusFilter === 'offline') {
			devices = devices.filter((d) => !d.online);
		} else if (statusFilter === 'alerts') {
			devices = devices.filter((d) => alertDeviceIds.has(d.id));
		}

		if (searchQuery) {
			const q = searchQuery.toLowerCase();
			devices = devices.filter(
				(d) => d.name.toLowerCase().includes(q) || d.type.toLowerCase().includes(q)
			);
		}

		return devices;
	});

	const criticalAlerts = $derived(data.alerts.filter((a) => a.severity === 'critical'));
	const warningAlerts = $derived(data.alerts.filter((a) => a.severity === 'warning'));
	const activeScenario = $derived(
		scenarioDocument?.scenarios.find(
			(scenario) => scenario.name === scenarioDocument?.status.active
		)
	);
	const consoleTools = $derived(
		Object.entries(consoleFeatureMatrix).map(([key, feature]) => ({
			key,
			feature,
			enabled: isConsoleFeatureEnabled(feature, data.capabilities)
		}))
	);

	type FilterKey = 'all' | 'online' | 'alerts' | 'offline';
	const filterOptions: { key: FilterKey; label: string }[] = [
		{ key: 'all', label: 'All' },
		{ key: 'online', label: 'Online' },
		{ key: 'alerts', label: 'Needs Attention' },
		{ key: 'offline', label: 'Offline' }
	];

	let greeting = $state('Good evening.');

	$effect(() => {
		const currentHour = new Date().getHours();
		if (currentHour >= 5 && currentHour < 12) {
			greeting = 'Good morning.';
		} else if (currentHour >= 12 && currentHour < 17) {
			greeting = 'Good afternoon.';
		}

		isLoading = false;
	});

	$effect(() => {
		if (scenarioDocument) return;
		scenarioDocument = data.scenarios;
		selectedScenario = data.scenarios.scenarios[0]?.name ?? '';
	});

	$effect(() => {
		if (!browser || !data.capabilities.transports.websocket?.enabled) return;

		const unsubscribe = connection.onMessage((message) => {
			try {
				eventStream.add(parseEventMessage(message));
			} catch {
				// Invalid event payloads are ignored after failing the runtime boundary.
			}
		});

		connection.connect(eventStreamUrl());

		return () => {
			unsubscribe();
			connection.disconnect();
		};
	});

	async function startSelectedScenario() {
		if (!selectedScenario) return;
		scenarioPending = true;
		scenarioError = null;
		try {
			const status = await dkoi.scenarios.start(selectedScenario);
			if (scenarioDocument) {
				scenarioDocument = { ...scenarioDocument, active: status.active, status };
			}
		} catch (error) {
			scenarioError = error instanceof Error ? error.message : 'Cannot start scenario.';
		} finally {
			scenarioPending = false;
		}
	}

	async function resetScenario() {
		scenarioPending = true;
		scenarioError = null;
		try {
			const status = await dkoi.scenarios.reset();
			if (scenarioDocument) {
				scenarioDocument = { ...scenarioDocument, active: status.active, status };
			}
		} catch (error) {
			scenarioError = error instanceof Error ? error.message : 'Cannot reset scenario.';
		} finally {
			scenarioPending = false;
		}
	}
</script>

<svelte:head>
	<title>DKOI Console</title>
</svelte:head>

{#if isLoading}
	<div class="h-14 animate-pulse rounded-lg bg-bg-hover"></div>

	<div class="mt-8 grid grid-cols-[repeat(auto-fill,minmax(320px,1fr))] gap-5">
		{#each Array.from({ length: 6 }, (_item, index) => index) as index (index)}
			<div
				class="flex min-h-[6.5rem] flex-col gap-2 rounded-lg border border-border bg-bg-elevated p-5"
			>
				<div class="flex items-center justify-between">
					<div class="h-2 w-2 animate-pulse rounded-full bg-bg-hover"></div>
					<div class="h-4 w-14 animate-pulse rounded-sm bg-bg-hover"></div>
				</div>
				<div class="h-5 w-32 animate-pulse rounded-sm bg-bg-hover"></div>
				<div class="mt-3 border-t border-border-subtle pt-4">
					<div class="h-8 w-24 animate-pulse rounded-sm bg-bg-hover"></div>
					<div class="mt-2 h-3 w-20 animate-pulse rounded-sm bg-bg-hover"></div>
				</div>
				<div class="mt-auto h-3 w-28 animate-pulse rounded-sm bg-bg-hover"></div>
			</div>
		{/each}
	</div>
{:else}
	<div
		class="dashboard-section-enter mb-10 flex flex-col items-start gap-5 sm:flex-row sm:items-center"
		style="--enter-delay: 0ms"
	>
		<div
			class="flex h-16 w-16 shrink-0 items-center justify-center rounded-2xl border border-border-subtle bg-bg-surface shadow-sm"
		>
			<img src={asset('apple-touch-icon.png')} alt="Dkoi Logo" class="h-10 w-10 drop-shadow-sm" />
		</div>
		<div>
			<h1
				class="font-display text-3xl leading-tight font-light tracking-tight text-fg-heading sm:text-4xl"
			>
				{greeting}
			</h1>
			<p class="mt-1.5 text-body font-light text-fg-secondary">
				Your system is online and actively monitoring your devices.
			</p>
		</div>
	</div>

	<div class="dashboard-section-enter" style="--enter-delay: 60ms">
		<HealthBar metrics={data.metrics} />
	</div>

	<section
		class="dashboard-section-enter mt-10 border-t border-border pt-8"
		style="--enter-delay: 110ms"
		aria-label="Console tools"
	>
		<div class="mb-4 flex items-center justify-between">
			<h2 class="text-h3 font-light tracking-tight text-fg-heading">Console Tools</h2>
			<span class="font-mono text-caption-sm tracking-tabular text-fg-muted tabular-nums">
				{consoleTools.filter((tool) => tool.enabled).length}/{consoleTools.length}
			</span>
		</div>
		<div class="flex flex-wrap gap-2">
			{#each consoleTools as tool (tool.key)}
				{#if tool.enabled}
					<a
						href={resolve(tool.feature.route as '/')}
						class="rounded-sm border border-border bg-bg-elevated px-3 py-2 text-caption-sm font-medium text-fg-secondary transition-colors hover:border-accent hover:text-accent focus-visible:ring-2 focus-visible:ring-accent focus-visible:outline-none"
					>
						{tool.feature.label}
					</a>
				{:else}
					<span
						class="rounded-sm border border-border-subtle bg-bg-surface px-3 py-2 text-caption-sm font-medium text-fg-disabled"
						aria-disabled="true"
					>
						{tool.feature.label}
					</span>
				{/if}
			{/each}
		</div>
	</section>

	{#if data.alerts.length > 0}
		<section
			class="dashboard-section-enter mt-10"
			style="--enter-delay: 150ms"
			aria-label="Active alerts"
		>
			<h2 class="mb-3 text-h3 font-light tracking-tight text-fg-heading">Active Alerts</h2>
			<div class="flex flex-col gap-2">
				{#each criticalAlerts as alert (alert.deviceId + alert.fieldKey + alert.timestamp)}
					<AlertCard {alert} />
				{/each}
				{#each warningAlerts as alert (alert.deviceId + alert.fieldKey + alert.timestamp)}
					<AlertCard {alert} />
				{/each}
			</div>
		</section>
	{/if}

	<section class="dashboard-section-enter mt-12" style="--enter-delay: 270ms" aria-label="Devices">
		<div class="mb-6 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
			<h2 class="text-h3 font-light tracking-tight text-fg-heading">
				Devices
				<span class="ml-2 text-body font-light tracking-tabular text-fg-muted tabular-nums"
					>({filteredDevices.length})</span
				>
			</h2>
			<div class="flex flex-col gap-3 sm:flex-row sm:items-center">
				<div class="relative w-full sm:w-auto">
					<svg
						class="absolute top-1/2 left-3 h-4 w-4 -translate-y-1/2 text-fg-muted"
						viewBox="0 0 24 24"
						fill="none"
						stroke="currentColor"
						stroke-width="2"
						stroke-linecap="round"
						stroke-linejoin="round"
					>
						<circle cx="11" cy="11" r="8" />
						<line x1="21" y1="21" x2="16.65" y2="16.65" />
					</svg>
					<input
						type="text"
						placeholder="Search devices…"
						bind:value={searchQuery}
						class="h-9 w-full rounded-sm border border-border bg-bg-elevated pr-3 pl-9 text-btn-sm font-normal text-fg-heading placeholder:text-fg-muted focus-visible:ring-2 focus-visible:ring-accent focus-visible:outline-none sm:w-64"
					/>
				</div>
				<div class="flex items-center gap-0.5 rounded-sm border border-border bg-bg-surface p-0.5">
					{#each filterOptions as opt (opt.key)}
						<button
							class="duration-normal rounded-sm px-3 py-1 text-caption-sm font-medium transition-all ease-out focus-visible:ring-2 focus-visible:ring-accent focus-visible:outline-none {statusFilter ===
							opt.key
								? 'bg-accent text-white shadow-xs'
								: 'text-fg-muted hover:bg-bg-hover hover:text-fg-secondary'}"
							onclick={() => (statusFilter = opt.key)}
						>
							{opt.label}
						</button>
					{/each}
				</div>
			</div>
		</div>

		{#if filteredDevices.length === 0}
			<div
				class="flex min-h-[16rem] flex-col items-center justify-center rounded-lg border border-border bg-bg-surface py-12 shadow-inner"
			>
				<svg
					class="mb-4 h-12 w-12 text-fg-disabled opacity-70"
					viewBox="0 0 24 24"
					fill="none"
					stroke="currentColor"
					stroke-width="1"
					stroke-linecap="round"
					stroke-linejoin="round"
				>
					<rect x="2" y="3" width="20" height="14" rx="2" ry="2" />
					<line x1="8" y1="21" x2="16" y2="21" />
					<line x1="12" y1="17" x2="12" y2="21" />
				</svg>
				{#if searchQuery || statusFilter !== 'all'}
					<p class="text-body font-light text-fg-muted">
						We couldn't find any devices matching those filters.
					</p>
					<button
						class="mt-3 text-caption-sm font-medium text-accent transition-colors hover:text-accent-hover"
						onclick={() => {
							searchQuery = '';
							statusFilter = 'all';
						}}
					>
						Clear filters
					</button>
				{:else}
					<p class="text-body font-light text-fg-muted">No devices connected.</p>
					<p class="mt-1.5 text-caption-sm text-fg-disabled">
						Add your first device to start monitoring your system.
					</p>
				{/if}
			</div>
		{:else}
			<div class="grid grid-cols-1 gap-4 sm:grid-cols-2 lg:grid-cols-3">
				{#each filteredDevices as device (device.id)}
					<DeviceCard {device} primaryReading={data.primaryReadings[device.id] ?? null} />
				{/each}
			</div>
		{/if}
	</section>

	<section
		class="dashboard-section-enter mt-16 border-t border-border pt-10"
		style="--enter-delay: 420ms"
		aria-label="System metrics"
	>
		<div class="grid grid-cols-2 gap-8 sm:grid-cols-4">
			<div>
				<span class="text-micro font-medium tracking-[0.04em] text-fg-muted uppercase">Devices</span
				>
				<p class="mt-2 font-mono text-h2 font-light tracking-tabular text-fg-heading tabular-nums">
					{data.metrics.totalDevices}
				</p>
			</div>
			<div>
				<span class="text-micro font-medium tracking-[0.04em] text-fg-muted uppercase">Online</span>
				<p
					class="mt-2 font-mono text-h2 font-light tracking-tabular text-success-text tabular-nums"
				>
					{data.metrics.onlineCount}
				</p>
			</div>
			<div>
				<span class="text-micro font-medium tracking-[0.04em] text-fg-muted uppercase">Uptime</span>
				<p class="mt-2 font-mono text-h2 font-light tracking-tabular text-fg-heading tabular-nums">
					{data.metrics.systemUptime.toFixed(1)}%
				</p>
			</div>
			<div>
				<span class="text-micro font-medium tracking-[0.04em] text-fg-muted uppercase"
					>Avg Latency</span
				>
				<p class="mt-2 font-mono text-h2 font-light tracking-tabular text-fg-heading tabular-nums">
					{data.metrics.avgLatency !== null ? `${data.metrics.avgLatency}ms` : '—'}
				</p>
			</div>
		</div>
	</section>

	<section
		class="dashboard-section-enter mt-12 border-t border-border pt-10"
		style="--enter-delay: 480ms"
		aria-label="Scenario control"
	>
		{#if scenarioDocument}
			<div class="mb-5 flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
				<div>
					<h2 class="text-h3 font-light tracking-tight text-fg-heading">Scenario</h2>
					<p class="mt-1 text-caption-sm font-light text-fg-muted">
						{#if scenarioDocument.enabled}
							{scenarioDocument.status.active
								? `${scenarioDocument.status.active} running`
								: 'No scenario running'}
						{:else}
							Scenario support is not enabled.
						{/if}
					</p>
				</div>

				{#if scenarioDocument.enabled}
					<div class="flex flex-col gap-2 sm:flex-row sm:items-center">
						<label class="sr-only" for="scenario-select">Scenario</label>
						<select
							id="scenario-select"
							bind:value={selectedScenario}
							class="h-9 rounded-sm border border-border bg-bg-elevated px-3 text-btn-sm text-fg-heading focus-visible:ring-2 focus-visible:ring-accent focus-visible:outline-none"
						>
							{#each scenarioDocument.scenarios as scenario (scenario.name)}
								<option value={scenario.name}>{scenario.name}</option>
							{/each}
						</select>
						<button
							type="button"
							class="h-9 rounded-sm bg-accent px-4 text-btn-sm font-normal text-white transition-colors hover:bg-accent-hover disabled:opacity-50"
							disabled={scenarioPending || !selectedScenario}
							onclick={startSelectedScenario}
						>
							Start scenario
						</button>
						<button
							type="button"
							class="h-9 rounded-sm border border-border px-4 text-btn-sm font-normal text-fg-secondary transition-colors hover:bg-bg-hover disabled:opacity-50"
							disabled={scenarioPending || !scenarioDocument.status.active}
							onclick={resetScenario}
						>
							Reset scenario
						</button>
					</div>
				{/if}
			</div>

			{#if scenarioDocument.enabled}
				<div
					class="grid grid-cols-2 gap-4 rounded-lg border border-border bg-bg-elevated p-5 shadow-sm sm:grid-cols-4"
				>
					<div>
						<span class="text-micro font-medium tracking-[0.04em] text-fg-muted uppercase"
							>Elapsed</span
						>
						<p
							class="mt-2 font-mono text-h3 font-light tracking-tabular text-fg-heading tabular-nums"
						>
							{scenarioDocument.status.elapsed.toFixed(1)}s
						</p>
					</div>
					<div>
						<span class="text-micro font-medium tracking-[0.04em] text-fg-muted uppercase"
							>Steps</span
						>
						<p
							class="mt-2 font-mono text-h3 font-light tracking-tabular text-fg-heading tabular-nums"
						>
							{scenarioDocument.status.appliedSteps}/{scenarioDocument.status.totalSteps}
						</p>
					</div>
					<div>
						<span class="text-micro font-medium tracking-[0.04em] text-fg-muted uppercase"
							>Assertions</span
						>
						<p
							class="mt-2 text-h3 font-light {scenarioDocument.status.assertionsPassed
								? 'text-success-text'
								: 'text-danger-text'}"
						>
							{scenarioDocument.status.assertionsComplete ? 'Complete' : 'Pending'}
						</p>
					</div>
					<div>
						<span class="text-micro font-medium tracking-[0.04em] text-fg-muted uppercase"
							>Timeline</span
						>
						<p
							class="mt-2 font-mono text-h3 font-light tracking-tabular text-fg-heading tabular-nums"
						>
							{activeScenario?.timeline.length ?? 0}
						</p>
					</div>
				</div>
			{/if}
		{/if}

		{#if scenarioError}
			<p class="mt-3 text-caption-sm text-danger-text">{scenarioError}</p>
		{/if}
	</section>

	<section
		class="dashboard-section-enter mt-12 border-t border-border pt-10"
		style="--enter-delay: 520ms"
		aria-label="Protocol trace"
	>
		<div class="mb-5 flex items-center justify-between">
			<h2 class="text-h3 font-light tracking-tight text-fg-heading">Protocol Trace</h2>
			<div
				class="flex items-center gap-3 text-caption-sm font-light tracking-tabular text-fg-muted tabular-nums"
			>
				<span>{connection.status}</span>
				<span>{eventStream.events.length} events</span>
				<span>{data.protocolTrace.length} channels</span>
			</div>
		</div>
		<div class="overflow-hidden rounded-lg border border-border bg-bg-elevated shadow-sm">
			<table class="w-full text-sm">
				<tbody>
					{#each data.protocolTrace as event (event.protocol + event.detail)}
						<tr
							class="border-b border-border-subtle transition-colors last:border-b-0 hover:bg-bg-surface/80"
						>
							<td
								class="w-36 px-4 py-3 text-micro font-medium tracking-[0.04em] text-fg-muted uppercase"
							>
								{event.protocol}
							</td>
							<td class="px-4 py-3 font-mono text-caption-sm text-fg-secondary">
								{event.detail}
							</td>
						</tr>
					{/each}
				</tbody>
			</table>
		</div>
	</section>
{/if}
