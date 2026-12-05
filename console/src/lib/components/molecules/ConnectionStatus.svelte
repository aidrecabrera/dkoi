<script lang="ts">
	import StateBadge from '../primitives/StateBadge.svelte';
	import { formatNumber } from '#lib/utils/formatters.js';

	interface Props {
		status: 'connected' | 'reconnecting' | 'disconnected' | 'error';
		latencyMs: number | null;
	}

	let { status, latencyMs }: Props = $props();

	const statusMap = $derived.by(() => {
		if (status === 'connected') return { key: 'online' as const, label: 'Connected' };
		if (status === 'reconnecting') return { key: 'stale' as const, label: 'Reconnecting' };
		if (status === 'error') return { key: 'fault' as const, label: 'Error' };
		return { key: 'offline' as const, label: 'Disconnected' };
	});
</script>

<div class="flex items-center gap-2">
	<StateBadge status={statusMap.key} size="sm" />
	<span class="text-caption-sm font-normal text-fg-secondary">{statusMap.label}</span>
	{#if status === 'connected' && latencyMs !== null}
		<span class="font-mono text-caption-sm text-fg-muted tabular-nums"
			>{formatNumber(latencyMs, 0)}ms</span
		>
	{/if}
</div>
