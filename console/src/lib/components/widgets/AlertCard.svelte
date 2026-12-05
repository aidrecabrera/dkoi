<script lang="ts">
	import { resolve } from '$app/paths';
	/* eslint svelte/no-navigation-without-resolve: "off" */

	import type { DeviceAlert } from '#lib/types/device.js';
	import { formatTimestamp } from '#lib/utils/formatters.js';

	interface Props {
		alert: DeviceAlert;
	}

	let { alert }: Props = $props();

	const isCritical = $derived(alert.severity === 'critical');

	const bgStyle = $derived(
		isCritical ? 'bg-danger-subtle border-danger/20' : 'bg-warning-subtle border-warning/20'
	);

	const chipStyle = $derived(
		isCritical
			? 'border-danger/25 bg-danger-muted text-danger-text'
			: 'border-warning/25 bg-warning-muted text-warning-text'
	);

	const iconColor = $derived(isCritical ? 'text-danger' : 'text-warning');
</script>

<a
	href={resolve('/devices/[id]', { id: alert.deviceId })}
	aria-label="{isCritical ? 'Critical' : 'Warning'}: {alert.deviceName} — {alert.message}"
	class="alert-row-pressable flex gap-3 rounded-lg border px-4 py-3 shadow-sm focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg-app focus-visible:outline-none {bgStyle}"
>
	<svg
		class="mt-0.5 h-5 w-5 shrink-0 {iconColor}"
		viewBox="0 0 24 24"
		fill="none"
		stroke="currentColor"
		stroke-width="2"
		stroke-linecap="round"
		stroke-linejoin="round"
		aria-hidden="true"
	>
		<path d="m21.73 18-8-14a2 2 0 0 0-3.48 0l-8 14A2 2 0 0 0 4 21h16a2 2 0 0 0 1.73-3Z" />
		<line x1="12" y1="9" x2="12" y2="13" />
		<line x1="12" y1="17" x2="12.01" y2="17" />
	</svg>
	<div class="min-w-0 flex-1">
		<div class="flex flex-wrap items-center gap-2">
			<span
				class="rounded-sm border px-2 py-0.5 text-micro font-light tracking-wider uppercase {chipStyle}"
			>
				{isCritical ? 'Critical' : 'Warning'}
			</span>
		</div>
		<p
			class="mt-2 truncate font-display text-h3 leading-tight font-light tracking-tight text-fg-heading"
		>
			{alert.deviceName}
		</p>
		<p class="mt-1 line-clamp-2 text-body font-light text-fg-secondary">
			{alert.message}
		</p>
		<div class="mt-2 flex flex-wrap items-center gap-x-2 gap-y-0.5 text-caption-sm text-fg-muted">
			<span>{alert.fieldLabel}</span>
			<span class="text-fg-disabled" aria-hidden="true">·</span>
			<span class="tracking-tabular tabular-nums">{formatTimestamp(alert.timestamp)}</span>
		</div>
	</div>
</a>
