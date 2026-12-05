<script lang="ts">
	import { resolve } from '$app/paths';
	/* eslint svelte/no-navigation-without-resolve: "off" */

	import { onDestroy } from 'svelte';

	import { API_CONFIG } from '#lib/config.js';
	import { dkoi } from '#lib/dkoi/client.js';
	import type { ClockStatus, ScenarioStatus } from '#lib/dkoi/validators.js';

	import type { PageProps } from './$types';

	let { data }: PageProps = $props();

	const FAULT_BUTTONS = [
		{ kind: 'stuck', label: 'Stick field', needsField: true },
		{ kind: 'noise_burst', label: 'Noise burst', needsField: true },
		{ kind: 'modbus_no_response', label: 'Modbus silent', needsField: false },
		{ kind: 'mqtt_disconnect', label: 'MQTT disconnect', needsField: false }
	] as const;

	let selectedScenario = $state('');
	let status = $state<ScenarioStatus | null>(null);
	let clock = $state<ClockStatus | null>(null);
	let pending = $state(false);
	let error = $state<string | null>(null);
	let advanceBy = $state('10s');
	let faultDevice = $state('');
	let faultField = $state('');
	let faultDuration = $state('10s');

	$effect(() => {
		if (status) return;
		status = data.scenarios.status;
		clock = data.clock;
		selectedScenario = data.scenarios.scenarios[0]?.name ?? '';
		faultDevice = data.devices[0]?.id ?? '';
	});

	const fields = $derived(
		data.devices.find((device) => device.id === faultDevice)?.telemetry ?? []
	);
	$effect(() => {
		if (!fields.includes(faultField)) faultField = fields[0] ?? '';
	});

	const manual = $derived(clock?.mode === 'manual');
	const timeline = $derived(status?.timeline ?? []);
	const seconds = $derived(status?.scenarioSeconds ?? 0);
	const span = $derived(
		Math.max(
			seconds,
			...timeline.map((step) => step.at),
			...(status?.assertions ?? []).map((r) => r.at),
			1
		)
	);
	const pendingAssertions = $derived(
		Math.max(0, (status?.assertionCount ?? 0) - (status?.assertions.length ?? 0))
	);
	const failed = $derived((status?.assertions ?? []).filter((result) => !result.passed));

	async function run(action: () => Promise<unknown>, message: string) {
		pending = true;
		error = null;
		try {
			await action();
			await refresh();
		} catch (caught) {
			error = caught instanceof Error ? caught.message : message;
		} finally {
			pending = false;
		}
	}

	async function refresh() {
		[status, clock] = await Promise.all([dkoi.scenarios.status(), dkoi.clock.get()]);
	}

	// a realtime clock moves on its own: poll while a scenario runs
	const poll = setInterval(() => {
		if (status?.active && !manual && !clock?.paused && !pending) refresh().catch(() => undefined);
	}, 1000);
	onDestroy(() => clearInterval(poll));

	function traceUrl(path: string) {
		return `${API_CONFIG.baseUrl}${path}`;
	}

	function faultBody(kind: string, needsField: boolean) {
		return {
			device: faultDevice,
			kind,
			duration: faultDuration,
			...(needsField ? { field: faultField } : {})
		};
	}
</script>

<svelte:head>
	<title>Scenarios | DKOI Console</title>
</svelte:head>

<div class="mb-10">
	<a
		href={resolve('/console')}
		class="text-caption-sm font-medium text-accent transition-colors hover:text-accent-hover"
	>
		Back to console
	</a>
	<h1 class="mt-4 font-display text-3xl leading-tight font-light tracking-tight text-fg-heading">
		Scenarios
	</h1>
	<p class="mt-2 max-w-2xl text-body font-light text-fg-secondary">
		Run a scenario, move the clock, inject faults, and read each assertion as it is decided.
	</p>
</div>

{#if !status || !data.capabilities.features.scenarios || !status.enabled}
	<section
		class="rounded-lg border border-border bg-bg-elevated p-6 shadow-sm"
		aria-label="Scenario support"
	>
		<h2 class="text-h3 font-light tracking-tight text-fg-heading">
			Scenario support is not enabled.
		</h2>
		<p class="mt-2 text-caption-sm text-fg-muted">
			Start dkoi with a project that includes scenarios to enable this view.
		</p>
	</section>
{:else}
	<section
		class="rounded-lg border border-border bg-bg-elevated p-5 shadow-sm"
		aria-label="Scenario controls"
	>
		<div class="flex flex-col gap-4 sm:flex-row sm:items-center sm:justify-between">
			<div>
				<h2 class="text-h3 font-light tracking-tight text-fg-heading" data-testid="active-scenario">
					{status.active ?? 'No scenario running'}
				</h2>
				<p class="mt-1 text-caption-sm text-fg-muted">
					{status.appliedSteps}/{status.totalSteps} steps applied
				</p>
			</div>

			<div class="flex flex-col gap-2 sm:flex-row sm:items-center">
				<label class="sr-only" for="scenario-select">Scenario</label>
				<select
					id="scenario-select"
					bind:value={selectedScenario}
					class="h-9 rounded-sm border border-border bg-bg-elevated px-3 text-btn-sm text-fg-heading focus-visible:ring-2 focus-visible:ring-accent focus-visible:outline-none"
				>
					{#each data.scenarios.scenarios as scenario (scenario.name)}
						<option value={scenario.name}>{scenario.name}</option>
					{/each}
				</select>
				<button
					type="button"
					class="h-9 rounded-sm bg-accent px-4 text-btn-sm font-normal text-white transition-colors hover:bg-accent-hover disabled:opacity-50"
					disabled={pending || !selectedScenario}
					onclick={() =>
						run(() => dkoi.scenarios.start(selectedScenario), 'Cannot start scenario.')}
				>
					Start scenario
				</button>
				<button
					type="button"
					class="h-9 rounded-sm border border-border px-4 text-btn-sm font-normal text-fg-secondary transition-colors hover:bg-bg-hover disabled:opacity-50"
					disabled={pending || !status.active}
					onclick={() => run(() => dkoi.scenarios.reset(), 'Cannot reset scenario.')}
				>
					Reset scenario
				</button>
			</div>
		</div>
		{#if error}
			<p class="mt-3 text-caption-sm text-danger-text" role="alert">{error}</p>
		{/if}
	</section>

	<section
		class="mt-6 rounded-lg border border-border bg-bg-elevated p-5 shadow-sm"
		aria-label="Clock"
	>
		<div class="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
			<div>
				<span class="text-micro font-medium tracking-[0.04em] text-fg-muted uppercase">
					Clock: {clock?.mode ?? 'unknown'}{clock?.paused ? ', paused' : ''}
				</span>
				<p
					class="mt-1 font-mono text-h3 font-light tracking-tabular text-fg-heading tabular-nums"
					data-testid="scenario-seconds"
				>
					{seconds.toFixed(1)}s
				</p>
			</div>
			<div class="flex flex-wrap items-center gap-2">
				{#if manual}
					<label class="sr-only" for="advance-by">Advance by</label>
					<input
						id="advance-by"
						bind:value={advanceBy}
						class="h-9 w-24 rounded-sm border border-border bg-bg-elevated px-3 text-btn-sm text-fg-heading"
					/>
					<button
						type="button"
						class="h-9 rounded-sm bg-accent px-4 text-btn-sm font-normal text-white transition-colors hover:bg-accent-hover disabled:opacity-50"
						disabled={pending}
						onclick={() => run(() => dkoi.clock.advance(advanceBy), 'Cannot advance the clock.')}
					>
						Advance clock
					</button>
				{:else if clock?.paused}
					<button
						type="button"
						class="h-9 rounded-sm bg-accent px-4 text-btn-sm font-normal text-white disabled:opacity-50"
						disabled={pending}
						onclick={() => run(() => dkoi.clock.resume(), 'Cannot resume the clock.')}
					>
						Resume
					</button>
				{:else}
					<button
						type="button"
						class="h-9 rounded-sm border border-border px-4 text-btn-sm font-normal text-fg-secondary disabled:opacity-50"
						disabled={pending}
						onclick={() => run(() => dkoi.clock.pause(), 'Cannot pause the clock.')}
					>
						Pause
					</button>
				{/if}
			</div>
		</div>

		{#if timeline.length}
			<div class="relative mt-6 h-10" aria-label="Timeline" role="img">
				<div class="absolute top-4 right-0 left-0 h-0.5 bg-border"></div>
				<div
					class="absolute top-4 left-0 h-0.5 bg-accent"
					style="width: {Math.min(100, (seconds / span) * 100)}%"
				></div>
				{#each timeline as step (step.index)}
					<div
						class="absolute top-2.5 size-3.5 -translate-x-1/2 rounded-full border-2 {step.applied
							? 'border-accent bg-accent'
							: 'border-border bg-bg-elevated'}"
						style="left: {(step.at / span) * 100}%"
						title="{step.name ?? `step ${step.index}`} at {step.at}s"
					></div>
				{/each}
			</div>
			<ol class="mt-2 grid gap-1 text-caption-sm" data-testid="timeline">
				{#each timeline as step (step.index)}
					<li class="flex gap-3 {step.applied ? 'text-fg-heading' : 'text-fg-muted'}">
						<span class="w-16 font-mono tabular-nums">{step.at}s</span>
						<span>{step.name ?? `step ${step.index}`}</span>
						<span class="text-fg-muted">{step.actions.join(', ')}</span>
						<span>{step.applied ? 'applied' : 'pending'}</span>
					</li>
				{/each}
			</ol>
		{/if}
	</section>

	<section
		class="mt-6 rounded-lg border border-border bg-bg-elevated p-5 shadow-sm"
		aria-label="Assertions"
	>
		<h2 class="text-h3 font-light tracking-tight text-fg-heading">
			Assertions
			<span class="ml-2 text-caption-sm text-fg-muted">
				{status.assertions.length - failed.length} passed, {failed.length} failed, {pendingAssertions}
				pending
			</span>
		</h2>
		<ul class="mt-3 grid gap-2">
			{#each status.assertions as result (result.index)}
				<li
					class="rounded-sm border border-border p-3"
					data-testid="assertion"
					data-passed={result.passed}
				>
					<div class="flex items-center gap-3 text-caption-sm">
						<span class={result.passed ? 'text-success-text' : 'text-danger-text'}>
							{result.passed ? 'PASS' : 'FAIL'}
						</span>
						<span class="font-mono tabular-nums">assertion {result.index}</span>
						<span class="text-fg-muted">decided at {result.at}s</span>
						{#if status.traces?.[String(result.index)]}
							<a
								class="ml-auto text-accent hover:text-accent-hover"
								href={traceUrl(status.traces[String(result.index)])}
								download="trace-{status.active}-{result.index}.jsonl"
							>
								Trace
							</a>
						{/if}
					</div>
					{#each result.failures as failure (failure)}
						<p class="mt-1 font-mono text-caption-sm text-danger-text">{failure}</p>
					{/each}
				</li>
			{:else}
				<li class="text-caption-sm text-fg-muted">No assertion decided yet.</li>
			{/each}
		</ul>
	</section>

	<section
		class="mt-6 rounded-lg border border-border bg-bg-elevated p-5 shadow-sm"
		aria-label="Faults"
	>
		<h2 class="text-h3 font-light tracking-tight text-fg-heading">Faults</h2>
		<div class="mt-3 flex flex-wrap items-center gap-2">
			<label class="sr-only" for="fault-device">Device</label>
			<select
				id="fault-device"
				bind:value={faultDevice}
				class="h-9 rounded-sm border border-border bg-bg-elevated px-3 text-btn-sm text-fg-heading"
			>
				{#each data.devices as device (device.id)}
					<option value={device.id}>{device.id}</option>
				{/each}
			</select>
			<label class="sr-only" for="fault-field">Field</label>
			<select
				id="fault-field"
				bind:value={faultField}
				class="h-9 rounded-sm border border-border bg-bg-elevated px-3 text-btn-sm text-fg-heading"
			>
				{#each fields as name (name)}
					<option value={name}>{name}</option>
				{/each}
			</select>
			<label class="sr-only" for="fault-duration">Duration</label>
			<input
				id="fault-duration"
				bind:value={faultDuration}
				class="h-9 w-24 rounded-sm border border-border bg-bg-elevated px-3 text-btn-sm text-fg-heading"
			/>
			{#each FAULT_BUTTONS as button (button.kind)}
				<button
					type="button"
					class="h-9 rounded-sm border border-border px-3 text-btn-sm font-normal text-fg-secondary transition-colors hover:bg-bg-hover disabled:opacity-50"
					disabled={pending || !faultDevice || (button.needsField && !faultField)}
					onclick={() =>
						run(
							() => dkoi.faults.start(faultBody(button.kind, button.needsField)),
							'Cannot start the fault.'
						)}
				>
					{button.label}
				</button>
			{/each}
		</div>
		<ul class="mt-3 grid gap-1 text-caption-sm" data-testid="faults">
			{#each status.faults ?? [] as fault (`${fault.device}-${fault.kind}-${fault.startTick}`)}
				<li class="font-mono">
					{fault.kind} on {fault.device}{fault.field ? `.${fault.field}` : ''}, ticks {fault.startTick}
					to {fault.endTick}
				</li>
			{:else}
				<li class="text-fg-muted">No active fault.</li>
			{/each}
		</ul>
	</section>

	<section
		class="mt-6 rounded-lg border border-border bg-bg-elevated p-5 shadow-sm"
		aria-label="System under test"
	>
		<h2 class="text-h3 font-light tracking-tight text-fg-heading">
			What the system under test did
		</h2>
		<ul class="mt-3 grid gap-1 text-caption-sm" data-testid="observations">
			{#each status.observations ?? [] as item, position (position)}
				<li class="flex gap-3 font-mono">
					<span class="w-16 tabular-nums">{item.t.toFixed(1)}s</span>
					<span>{item.channel}{item.topic ? ` ${item.topic}` : ''}</span>
					<span class="truncate text-fg-muted">{JSON.stringify(item.payload)}</span>
				</li>
			{:else}
				<li class="text-fg-muted">
					Nothing observed. A scenario's observe channels record what the system under test sends
					and writes.
				</li>
			{/each}
		</ul>
	</section>
{/if}
