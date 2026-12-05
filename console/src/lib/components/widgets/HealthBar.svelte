<script lang="ts">
	import type { SystemMetrics } from '#lib/types/device.js';

	interface Props {
		metrics: SystemMetrics;
	}

	let { metrics }: Props = $props();

	const hasAlerts = $derived(metrics.alertCount > 0);
	const hasOffline = $derived(metrics.offlineCount > 0);
	const overallStatus = $derived.by(() => {
		if (metrics.alertCount > 0) return 'alerting' as const;
		if (metrics.offlineCount > 0) return 'degraded' as const;
		return 'healthy' as const;
	});

	const barStyle = $derived.by(() => {
		if (overallStatus === 'alerting') return 'bg-danger-muted border-danger/30 text-danger-text';
		if (overallStatus === 'degraded') return 'bg-warning-muted border-warning/30 text-warning-text';
		return 'bg-success-muted border-success/30 text-success-text';
	});
</script>

<div
	class="duration-slow flex flex-col gap-3 rounded-lg border px-5 py-3 shadow-sm transition-[background-color,border-color,color] ease-default sm:flex-row sm:items-center sm:justify-between sm:gap-x-6 sm:gap-y-2 {barStyle}"
	role="status"
	aria-live="polite"
	aria-label="System health status"
>
	<div class="flex min-w-0 flex-1 flex-wrap items-center gap-x-6 gap-y-2">
		{#if overallStatus === 'healthy'}
			<span class="flex items-center gap-2">
				<span class="inline-block h-2 w-2 shrink-0 rounded-full bg-success"></span>
				<span class="text-btn-sm font-light">All systems normal</span>
			</span>
		{:else}
			{#if metrics.onlineCount > 0}
				<span class="flex items-center gap-2">
					<span class="inline-block h-2 w-2 shrink-0 rounded-full bg-success"></span>
					<span class="text-btn-sm font-light"
						><span class="font-normal tabular-nums">{metrics.onlineCount}</span> online</span
					>
				</span>
			{/if}
			{#if hasAlerts}
				<span class="flex items-center gap-2">
					<span class="inline-block h-2 w-2 shrink-0 rounded-full bg-danger"></span>
					<span class="text-btn-sm font-light"
						><span class="font-normal tabular-nums">{metrics.alertCount}</span>
						alert{metrics.alertCount !== 1 ? 's' : ''}</span
					>
				</span>
			{/if}
			{#if hasOffline}
				<span class="flex items-center gap-2">
					<span class="inline-block h-2 w-2 shrink-0 rounded-full bg-fg-disabled"></span>
					<span class="text-btn-sm font-light"
						><span class="font-normal tabular-nums">{metrics.offlineCount}</span> offline</span
					>
				</span>
			{/if}
		{/if}
	</div>

	<span class="shrink-0 text-caption-sm font-light text-fg-muted">
		Uptime
		<span class="ml-0.5 font-normal tracking-tabular text-fg-secondary tabular-nums"
			>{metrics.systemUptime.toFixed(1)}%</span
		>
	</span>
</div>
