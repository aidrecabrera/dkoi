<script lang="ts">
	/* eslint svelte/prefer-svelte-reactivity: "off" */

	import type { Device } from '#lib/types/device.js';
	import type { TelemetryField, TelemetryReading } from '#lib/types/telemetry.js';
	import type { ControlField } from '#lib/types/control.js';
	import { TelemetryStore } from '#lib/stores/telemetry.svelte.js';
	import { ControlStore } from '#lib/stores/control.svelte.js';
	import { dkoi, telemetryPayloadToReadings } from '#lib/dkoi/client.js';
	import { deviceStreamUrl, parseTelemetryPayload } from '#lib/dkoi/websocket.js';
	import StateBadge from '../primitives/StateBadge.svelte';
	import ConnectionStatus from '../molecules/ConnectionStatus.svelte';
	import SliderControl from '../molecules/SliderControl.svelte';
	import SwitchControl from '../molecules/SwitchControl.svelte';
	import EnumControl from '../molecules/EnumControl.svelte';
	import TimeSeriesChart from '../molecules/TimeSeriesChart.svelte';
	import FieldValue from '../primitives/FieldValue.svelte';
	import MeterAtom from '../primitives/MeterAtom.svelte';

	interface UnifiedField {
		field: TelemetryField;
		control?: ControlField;
	}

	interface ControlOnlyField {
		control: ControlField;
	}

	interface Props {
		device: Device;
		telemetryFields: TelemetryField[];
		controlFields: ControlField[];
		initialReadings?: Record<string, TelemetryReading>;
	}

	let { device, telemetryFields, controlFields, initialReadings }: Props = $props();

	const fieldStructure = $derived.by(() => {
		const controlMap = new Map(controlFields.map((c) => [c.key, c]));
		const usedControlKeys = new Set<string>();

		const unified: UnifiedField[] = telemetryFields.map((tf) => {
			const control = controlMap.get(tf.key);
			if (control) usedControlKeys.add(tf.key);
			return { field: tf, control };
		});

		const controlOnly: ControlOnlyField[] = controlFields
			.filter((cf) => !usedControlKeys.has(cf.key))
			.map((cf) => ({ control: cf }));

		return { unified, controlOnly };
	});

	let telemetryStore = $state<TelemetryStore | null>(null);
	let controlStore = $state<ControlStore | null>(null);
	let stream: WebSocket | null = null;
	let telemetryStatus = $derived(telemetryStore?.status ?? 'disconnected');
	let lastUpdate = $derived(
		telemetryStore && telemetryStore.lastMessageAt > 0 ? telemetryStore.lastMessageAt : null
	);

	let expandedField = $state<string | null>(null);
	let showMetadata = $state(false);
	let pendingConfirmation = $state<{
		fieldKey: string;
		fieldLabel: string;
		value: number;
		currentValue: number;
		unit: string;
		delta: string;
	} | null>(null);

	let controlValues = $state<Record<string, number | string | boolean>>({});

	$effect(() => {
		const ts = new TelemetryStore(device.id);
		const cs = new ControlStore(device.id, (controlKey, value) =>
			dkoi.devices.sendControl(device.id, controlKey, value)
		);
		telemetryStore = ts;
		controlStore = cs;

		if (initialReadings) {
			for (const reading of Object.values(initialReadings)) {
				ts.ingest(reading);
			}
		}

		stream = new WebSocket(deviceStreamUrl(device.id));
		stream.onmessage = (event) => {
			try {
				const payload = parseTelemetryPayload(String(event.data));
				const readings = telemetryPayloadToReadings(device.id, payload);
				for (const reading of Object.values(readings)) {
					ts.ingest(reading);
				}
			} catch {
				ts.error = new Error('Invalid telemetry stream payload');
			}
		};
		stream.onerror = () => {
			ts.error = new Error('Telemetry stream disconnected');
		};
		stream.onclose = () => {
			if (ts.status !== 'error') {
				ts.status = 'disconnected';
			}
		};

		return () => {
			stream?.close();
			stream = null;
			ts.destroy();
			cs.destroy();
		};
	});

	$effect(() => {
		const readings = telemetryStore?.readings ?? {};
		for (const cf of controlFields) {
			if (!(cf.key in controlValues)) {
				const reading = readings[cf.key] ?? initialReadings?.[cf.key];
				if (reading?.value !== null && reading?.value !== undefined) {
					controlValues[cf.key] = reading.value;
				} else if (cf.type === 'boolean') {
					controlValues[cf.key] = false;
				} else if (cf.type === 'enum') {
					controlValues[cf.key] = cf.enumValues?.[0] ?? '';
				} else {
					controlValues[cf.key] = cf.min ?? 0;
				}
			}
		}
	});

	const metadataEntries = $derived(Object.entries(device.metadata ?? {}));

	function handleSwitchChange(fieldKey: string, value: boolean) {
		controlValues[fieldKey] = value;
		controlStore?.sendCommand(fieldKey, value);
	}

	function handleEnumChange(fieldKey: string, value: string) {
		controlValues[fieldKey] = value;
		controlStore?.sendCommand(fieldKey, value);
	}

	function handleSliderCommit(fieldKey: string, value: number) {
		const reading = telemetryStore?.getReading(fieldKey);
		const currentVal = typeof reading?.value === 'number' ? reading.value : undefined;

		if (currentVal !== undefined) {
			const field =
				telemetryFields.find((f) => f.key === fieldKey) ??
				controlFields.find((c) => c.key === fieldKey);
			const range = (field?.max ?? 100) - (field?.min ?? 0);
			const threshold = range * 0.2;
			const delta = Math.abs(value - currentVal);

			if (delta > threshold) {
				const direction = value > currentVal ? 'above' : 'below';
				const deltaFormatted = Math.abs(value - currentVal).toFixed(field?.precision ?? 0);
				pendingConfirmation = {
					fieldKey,
					fieldLabel: field?.label ?? fieldKey,
					value,
					currentValue: currentVal,
					unit: field?.unit ?? '',
					delta: `${deltaFormatted}${field?.unit ? ` ${field.unit}` : ''} ${direction} current`
				};
				controlValues[fieldKey] = currentVal;
				return;
			}
		}

		controlValues[fieldKey] = value;
		controlStore?.sendCommand(fieldKey, value);
	}

	function confirmPendingCommand() {
		if (!pendingConfirmation) return;
		controlValues[pendingConfirmation.fieldKey] = pendingConfirmation.value;
		controlStore?.sendCommand(pendingConfirmation.fieldKey, pendingConfirmation.value);
		pendingConfirmation = null;
	}

	function cancelPendingCommand() {
		if (!pendingConfirmation) return;
		controlValues[pendingConfirmation.fieldKey] = pendingConfirmation.currentValue;
		pendingConfirmation = null;
	}

	function getPending(fieldKey: string): boolean {
		return controlStore?.getPending(fieldKey) === 'pending';
	}

	function getControlStatus(
		fieldKey: string
	): 'idle' | 'pending' | 'acknowledged' | 'rejected' | 'timeout' {
		return controlStore?.getPending(fieldKey) ?? 'idle';
	}

	let controlFlashTimers = new Map<string, ReturnType<typeof setTimeout>>();

	$effect(() => {
		if (!controlStore) return;
		for (const fieldKey of controlFields.map((c) => c.key)) {
			const status = getControlStatus(fieldKey);
			if (status === 'pending' || status === 'idle') {
				const t = controlFlashTimers.get(fieldKey);
				if (t) {
					clearTimeout(t);
					controlFlashTimers.delete(fieldKey);
				}
				continue;
			}
			if (
				(status === 'acknowledged' || status === 'rejected' || status === 'timeout') &&
				!controlFlashTimers.has(fieldKey)
			) {
				const timer = setTimeout(() => {
					controlFlashTimers.delete(fieldKey);
					controlStore?.clearStatus(fieldKey);
				}, 3000);
				controlFlashTimers.set(fieldKey, timer);
			}
		}
	});

	function toggleExpand(fieldKey: string) {
		expandedField = expandedField === fieldKey ? null : fieldKey;
	}

	function onRowKeydown(control: ControlField | undefined, fieldKey: string, e: KeyboardEvent) {
		if (control) return;
		if (e.key === 'Enter' || e.key === ' ') {
			e.preventDefault();
			toggleExpand(fieldKey);
		}
	}
</script>

<svelte:window
	onkeydown={(e) => {
		if (pendingConfirmation && e.key === 'Escape') cancelPendingCommand();
	}}
/>

{#snippet commandStatusFeedback(fieldKey: string)}
	{@const controlStatus = getControlStatus(fieldKey)}
	{#if controlStatus === 'acknowledged'}
		<span class="mt-2 flex items-center gap-1 text-caption-sm text-success-text">
			<svg
				class="h-3.5 w-3.5"
				viewBox="0 0 24 24"
				fill="none"
				stroke="currentColor"
				stroke-width="2.5"
				stroke-linecap="round"
				stroke-linejoin="round"
			>
				<path d="M5 13l4 4L19 7" />
			</svg>
			Command accepted
		</span>
	{:else if controlStatus === 'rejected'}
		<span class="mt-2 flex items-center gap-1 text-caption-sm text-danger-text">
			<svg
				class="h-3.5 w-3.5"
				viewBox="0 0 24 24"
				fill="none"
				stroke="currentColor"
				stroke-width="2.5"
				stroke-linecap="round"
				stroke-linejoin="round"
			>
				<path d="M18 6L6 18M6 6l12 12" />
			</svg>
			Command rejected
		</span>
	{:else if controlStatus === 'timeout'}
		<span class="mt-2 flex items-center gap-1 text-caption-sm text-warning-text">
			<svg
				class="h-3.5 w-3.5"
				viewBox="0 0 24 24"
				fill="none"
				stroke="currentColor"
				stroke-width="2.5"
				stroke-linecap="round"
				stroke-linejoin="round"
			>
				<circle cx="12" cy="12" r="10" />
				<polyline points="12 6 12 12 16 14" />
			</svg>
			Device didn't respond
			<button
				type="button"
				class="ml-1 text-accent transition-colors hover:text-accent-hover"
				onclick={() => {
					const cv = controlValues[fieldKey];
					controlStore?.sendCommand(fieldKey, cv);
				}}
			>
				Retry
			</button>
		</span>
	{/if}
{/snippet}

<div class="flex flex-col gap-6">
	<div class="flex flex-col gap-4">
		<div class="flex flex-col gap-4 md:flex-row md:items-start md:justify-between">
			<div class="flex flex-col gap-3">
				<div class="flex flex-wrap items-baseline gap-3">
					<h1 class="text-h1 font-light tracking-tight text-fg-heading">{device.name}</h1>
					<span
						class="rounded-sm border border-border bg-bg-surface px-2 py-0.5 text-micro font-medium tracking-[0.04em] text-fg-muted uppercase"
					>
						{device.type}
					</span>
				</div>
				<div class="flex items-center gap-4">
					<ConnectionStatus
						status={telemetryStatus === 'live'
							? 'connected'
							: telemetryStatus === 'stale'
								? 'reconnecting'
								: 'disconnected'}
						latencyMs={device.connection.latencyMs}
					/>
				</div>
			</div>
			{#if lastUpdate !== null}
				<div class="md:text-right">
					<span class="text-caption-sm tracking-tabular text-fg-muted tabular-nums">
						Updated {new Date(lastUpdate).toLocaleTimeString()}
					</span>
				</div>
			{/if}
		</div>
	</div>

	{#if telemetryFields.length === 0 && controlFields.length === 0}
		<div
			class="flex h-40 items-center justify-center rounded-lg border border-dashed border-border bg-bg-surface"
		>
			<span class="text-body font-light text-fg-muted">No fields configured for this device.</span>
		</div>
	{:else}
		<div class="grid grid-cols-[repeat(auto-fit,minmax(320px,1fr))] gap-5">
			{#each fieldStructure.unified as { field, control } (field.key)}
				{@const reading = telemetryStore?.getReading(field.key)}
				{@const value = reading?.value}
				{@const quality = reading?.quality ?? null}
				{@const isExpanded = expandedField === field.key}
				{@const timeSeries = telemetryStore?.getTimeSeries(field.key) ?? []}

				<div class="flex flex-col">
					<!-- svelte-ignore a11y_no_noninteractive_tabindex (expandable chart; keyboard via Enter/Space) -->
					<div
						class="group flex flex-col gap-3 rounded-lg border border-border bg-bg-elevated p-5 {control
							? 'shadow-sm'
							: 'card-pressable cursor-pointer'}"
						onclick={control ? undefined : () => toggleExpand(field.key)}
						onkeydown={control ? undefined : (e) => onRowKeydown(control, field.key, e)}
						role={control ? undefined : 'button'}
						tabindex={control ? undefined : 0}
						aria-expanded={control ? undefined : isExpanded}
					>
						<div class="flex items-center justify-between">
							<span class="text-micro font-medium tracking-[0.04em] text-fg-muted uppercase">
								{field.label}
							</span>
							{#if !control && (field.type === 'float' || field.type === 'integer')}
								<div
									class="flex items-center gap-1.5 text-fg-disabled transition-colors group-hover:text-fg-secondary"
								>
									<span class="text-micro font-medium tracking-[0.04em] uppercase">History</span>
									<svg
										class="h-3.5 w-3.5 shrink-0 {isExpanded
											? 'rotate-180'
											: ''} duration-normal transition-transform"
										viewBox="0 0 24 24"
										fill="none"
										stroke="currentColor"
										stroke-width="2"
									>
										<path d="m6 9 6 6 6-6" />
									</svg>
								</div>
							{/if}
						</div>

						{#if value === null || value === undefined}
							<div class="flex items-center gap-2">
								<span class="relative flex h-2 w-2">
									<span
										class="absolute inline-flex h-full w-full animate-ping rounded-full bg-fg-disabled opacity-75"
									></span>
									<span class="relative inline-flex h-2 w-2 rounded-full bg-fg-disabled"></span>
								</span>
								<span class="animate-pulse text-caption-sm font-light text-fg-muted"
									>Listening for updates…</span
								>
							</div>
						{:else if field.type === 'float' || field.type === 'integer'}
							<div class="flex items-baseline gap-2">
								<FieldValue
									value={value as number}
									unit={field.unit}
									precision={field.precision}
									type="number"
									size="hero"
								/>
								{#if quality}
									<span
										class="inline-block h-1.5 w-1.5 shrink-0 rounded-full {quality === 'bad'
											? 'bg-danger'
											: quality === 'uncertain'
												? 'bg-warning'
												: 'bg-success'}"
										title="Quality: {quality}"
									></span>
								{/if}
							</div>
							<MeterAtom
								value={value as number}
								min={field.min ?? 0}
								max={field.max ?? 100}
								variant={quality === 'bad'
									? 'danger'
									: quality === 'uncertain'
										? 'warning'
										: 'default'}
							/>
						{:else if field.type === 'enum'}
							<StateBadge
								status={(() => {
									const v = (value as string).toUpperCase();
									if (v === 'FAULT' || v === 'ERROR' || v === 'ALARM') return 'fault';
									if (v === 'IDLE' || v === 'STOPPED' || v === 'WARNING') return 'stale';
									return 'online';
								})()}
								label={value as string}
							/>
						{:else if field.type === 'boolean'}
							<StateBadge status={value ? 'online' : 'offline'} label={value ? 'ON' : 'OFF'} />
						{:else}
							<span class="font-mono text-body break-all text-fg-primary">{String(value)}</span>
						{/if}

						{#if control && control.writable}
							<div class="dashboard-section-enter mt-2 border-t border-border-subtle pt-4">
								{#if control.type === 'float' || control.type === 'integer'}
									{@const cv = controlValues[control.key] ?? control.min ?? 0}
									{@const currentVal = typeof value === 'number' ? value : undefined}
									<SliderControl
										field={control}
										value={cv as number}
										currentValue={currentVal}
										onCommit={(v) => handleSliderCommit(control.key, v)}
										disabled={!device.online}
										pending={getPending(control.key)}
									/>
									{@render commandStatusFeedback(control.key)}
								{:else if control.type === 'boolean'}
									{@const cv = controlValues[control.key] ?? false}
									{@const currentVal = typeof value === 'boolean' ? value : undefined}
									<SwitchControl
										field={control}
										value={cv as boolean}
										currentValue={currentVal}
										onCheckedChange={(v) => handleSwitchChange(control.key, v)}
										disabled={!device.online}
										pending={getPending(control.key)}
									/>
									{@render commandStatusFeedback(control.key)}
								{:else if control.type === 'enum'}
									{@const cv = controlValues[control.key] ?? control.enumValues?.[0] ?? ''}
									{@const currentVal = typeof value === 'string' ? value : undefined}
									<EnumControl
										field={control}
										value={cv as string}
										currentValue={currentVal}
										onValueChange={(v) => handleEnumChange(control.key, v)}
										disabled={!device.online}
										pending={getPending(control.key)}
									/>
									{@render commandStatusFeedback(control.key)}
								{/if}
							</div>
						{/if}
					</div>

					{#if !control && (field.type === 'float' || field.type === 'integer')}
						<div
							class="duration-slow grid transition-[grid-template-rows] ease-default {isExpanded
								? 'mt-2 grid-rows-[1fr]'
								: 'grid-rows-[0fr]'}"
						>
							<div class="overflow-hidden">
								<TimeSeriesChart
									{field}
									data={timeSeries}
									status={telemetryStore?.status ?? 'disconnected'}
								/>
							</div>
						</div>
					{/if}
				</div>
			{/each}

			{#each fieldStructure.controlOnly as { control } (control.key)}
				<div class="rounded-lg border border-border bg-bg-elevated p-5 shadow-sm">
					<span class="text-micro font-medium tracking-[0.04em] text-fg-muted uppercase">
						{control.label}
					</span>
					<div class="mt-4">
						{#if control.type === 'float' || control.type === 'integer'}
							{@const cv = controlValues[control.key] ?? control.min ?? 0}
							<SliderControl
								field={control}
								value={cv as number}
								onCommit={(v) => handleSliderCommit(control.key, v)}
								disabled={!device.online}
								pending={getPending(control.key)}
							/>
							{@render commandStatusFeedback(control.key)}
						{:else if control.type === 'boolean'}
							{@const cv = controlValues[control.key] ?? false}
							<SwitchControl
								field={control}
								value={cv as boolean}
								onCheckedChange={(v) => handleSwitchChange(control.key, v)}
								disabled={!device.online}
								pending={getPending(control.key)}
							/>
							{@render commandStatusFeedback(control.key)}
						{:else if control.type === 'enum'}
							{@const cv = controlValues[control.key] ?? control.enumValues?.[0] ?? ''}
							<EnumControl
								field={control}
								value={cv as string}
								onValueChange={(v) => handleEnumChange(control.key, v)}
								disabled={!device.online}
								pending={getPending(control.key)}
							/>
							{@render commandStatusFeedback(control.key)}
						{/if}
					</div>
				</div>
			{/each}
		</div>
	{/if}

	{#if !device.online}
		<div class="rounded-lg bg-warning-subtle px-4 py-3">
			<p class="text-body font-medium text-warning-text">Connection lost.</p>
			<p class="mt-1 text-caption-sm font-light text-warning-text opacity-90">
				We're showing the last recorded data. Controls will be available when the device reconnects.
			</p>
		</div>
	{/if}

	{#if pendingConfirmation}
		<!-- svelte-ignore a11y_click_events_have_key_events (backdrop dismiss; Escape handled on window) -->
		<div
			class="fixed inset-0 z-[300] flex items-center justify-center bg-black/40 backdrop-blur-sm"
			role="dialog"
			aria-modal="true"
			aria-label="Confirm control change"
			tabindex="-1"
			onclick={(e) => {
				if (e.target === e.currentTarget) cancelPendingCommand();
			}}
		>
			<div class="w-full max-w-sm rounded-lg border border-border bg-bg-elevated p-6 shadow-deep">
				<h3 class="text-h3 font-light tracking-tight text-fg-heading">Confirm change</h3>
				<div class="mt-4 flex flex-col gap-1">
					<span class="text-caption-sm font-medium text-fg-secondary"
						>Change {pendingConfirmation.fieldLabel} from:</span
					>
					<div class="flex items-baseline gap-2">
						<span
							class="font-mono text-body tracking-tabular text-fg-muted tabular-nums line-through"
							>{pendingConfirmation.currentValue.toFixed(1)}{pendingConfirmation.unit
								? ` ${pendingConfirmation.unit}`
								: ''}</span
						>
						<span class="text-fg-disabled">→</span>
						<span class="font-mono text-h2 font-light tracking-tabular text-accent tabular-nums"
							>{pendingConfirmation.value.toFixed(1)}{pendingConfirmation.unit
								? ` ${pendingConfirmation.unit}`
								: ''}</span
						>
					</div>
				</div>
				<p class="mt-4 text-caption-sm text-warning-text">
					This is {pendingConfirmation.delta}.
				</p>
				<div class="mt-5 flex items-center justify-end gap-3">
					<button
						type="button"
						class="rounded-sm border border-border px-4 py-2 text-btn-sm font-normal text-fg-secondary transition-colors hover:bg-bg-hover focus-visible:ring-2 focus-visible:ring-accent focus-visible:outline-none"
						onclick={cancelPendingCommand}
					>
						Cancel
					</button>
					<button
						type="button"
						class="rounded-sm bg-accent px-4 py-2 text-btn-sm font-normal text-white transition-colors hover:bg-accent-hover focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg-elevated focus-visible:outline-none"
						onclick={confirmPendingCommand}
					>
						Confirm
					</button>
				</div>
			</div>
		</div>
	{/if}

	<div class="mt-4 border-t border-border pt-6">
		<button
			type="button"
			class="group flex w-full items-center justify-between rounded-sm py-2 focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg-app focus-visible:outline-none"
			onclick={() => (showMetadata = !showMetadata)}
			aria-expanded={showMetadata}
		>
			<div class="flex items-center gap-2">
				<span
					class="text-body font-medium text-fg-heading transition-colors group-hover:text-accent"
					>Device Metadata</span
				>
				<span
					class="rounded-full bg-bg-surface px-2 py-0.5 text-caption-sm font-medium text-fg-muted tabular-nums"
				>
					{metadataEntries.length}
				</span>
			</div>
			<svg
				class="duration-normal h-4 w-4 text-fg-muted transition-transform {showMetadata
					? 'rotate-180'
					: ''}"
				viewBox="0 0 24 24"
				fill="none"
				stroke="currentColor"
				stroke-width="2"
				stroke-linecap="round"
				stroke-linejoin="round"
			>
				<path d="m6 9 6 6 6-6" />
			</svg>
		</button>

		<div
			class="duration-slow grid transition-[grid-template-rows] ease-default {showMetadata
				? 'mt-4 grid-rows-[1fr]'
				: 'mt-0 grid-rows-[0fr]'}"
		>
			<div class="overflow-hidden">
				{#if metadataEntries.length === 0}
					<div
						class="rounded-lg border border-border bg-bg-elevated px-4 py-6 text-center text-caption-sm text-fg-muted shadow-sm"
					>
						No metadata available.
					</div>
				{:else}
					<div class="overflow-hidden rounded-lg border border-border bg-bg-elevated shadow-sm">
						<table class="w-full text-sm">
							<tbody>
								{#each metadataEntries as [key, value] (key)}
									<tr
										class="border-b border-border-subtle transition-colors last:border-b-0 even:bg-bg-surface/40 hover:bg-bg-surface/80"
									>
										<td class="px-4 py-3 font-mono text-caption-sm text-fg-muted">{key}</td>
										<td class="px-4 py-3 text-fg-primary">
											{#if typeof value === 'object'}
												<pre class="text-caption-sm">{JSON.stringify(value, null, 2)}</pre>
											{:else}
												{String(value)}
											{/if}
										</td>
									</tr>
								{/each}
							</tbody>
						</table>
					</div>
				{/if}
			</div>
		</div>
	</div>
</div>
