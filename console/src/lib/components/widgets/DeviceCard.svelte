<script lang="ts">
	import { resolve } from '$app/paths';
	/* eslint svelte/no-navigation-without-resolve: "off" */

	import type { Device } from '#lib/types/device.js';
	import ConnectionStatus from '../molecules/ConnectionStatus.svelte';
	import { formatTimestamp } from '#lib/utils/formatters.js';

	interface Props {
		device: Device;
		primaryReading?: { value: number; unit: string; label: string; precision: number } | null;
	}

	let { device, primaryReading = null }: Props = $props();
</script>

<a
	href={resolve('/devices/[id]', { id: device.id })}
	aria-label="{device.name}, {device.type}, {device.online ? 'online' : 'offline'}"
	class="card-pressable group flex min-h-[6.5rem] flex-col gap-2 rounded-lg border border-border bg-bg-elevated p-5 focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg-app focus-visible:outline-none"
>
	<div class="flex items-center justify-between gap-2">
		<ConnectionStatus
			status={device.connection.status === 'connected'
				? 'connected'
				: device.connection.status === 'degraded'
					? 'reconnecting'
					: 'disconnected'}
			latencyMs={device.connection.latencyMs}
		/>
		<span
			class="rounded-sm border border-border bg-bg-surface px-2 py-0.5 text-micro font-light tracking-wider text-fg-muted uppercase"
		>
			{device.type}
		</span>
	</div>

	<h3 class="text-h3 leading-tight font-light tracking-tight text-fg-heading">
		{device.name}
	</h3>

	{#if device.online && primaryReading}
		<div class="mt-3 border-t border-border-subtle pt-4">
			<div class="flex items-baseline gap-2" data-telemetry-value>
				<span
					class="font-mono text-[length:var(--text-h2)] leading-[var(--leading-subheading)] font-light tracking-[var(--tracking-h2)] text-fg-heading tabular-nums"
				>
					{primaryReading.value.toFixed(primaryReading.precision)}
				</span>
				<span class="text-caption-sm font-light text-fg-muted">{primaryReading.unit}</span>
			</div>
			<span class="mt-1 block text-micro font-light text-fg-muted">{primaryReading.label}</span>
		</div>
	{:else if !device.online}
		<div class="mt-2 text-caption-sm font-light text-fg-muted">
			Last seen {formatTimestamp(device.lastSeen instanceof Date ? device.lastSeen.getTime() : 0)}
		</div>
	{:else}
		<div class="mt-2 text-caption-sm font-light text-fg-muted">No data</div>
	{/if}
</a>
