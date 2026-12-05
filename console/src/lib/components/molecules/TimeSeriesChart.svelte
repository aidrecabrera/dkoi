<script lang="ts">
	import type { TelemetryField } from '#lib/types/telemetry.js';
	import type { TimeSeriesPoint } from '#lib/types/telemetry.js';
	import FieldValue from '../primitives/FieldValue.svelte';
	import { createTimeSeriesConfig } from '#lib/utils/chart-theme.js';
	import { Chart, registerables } from 'chart.js';
	import { onDestroy } from 'svelte';

	Chart.register(...registerables);

	interface Props {
		field: TelemetryField;
		data: TimeSeriesPoint[];
		status: 'live' | 'stale' | 'disconnected' | 'error';
	}

	let { field, data, status }: Props = $props();

	let canvas: HTMLCanvasElement;
	let chart: Chart | null = $state(null);

	const latestValue = $derived(data.length > 0 ? data[data.length - 1].value : null);
	const precision = $derived(field.precision ?? 2);

	$effect(() => {
		if (!canvas) return;

		const ctx = canvas.getContext('2d');
		if (!ctx) return;

		if (!chart) {
			chart = new Chart(ctx, createTimeSeriesConfig(field, data) as never);
		} else {
			chart.data.labels = data.map((point) => new Date(point.timestamp).toLocaleTimeString());
			chart.data.datasets[0].data = data.map((point) => point.value);
			chart.update('none');
		}
	});

	onDestroy(() => {
		chart?.destroy();
		chart = null;
	});
</script>

<div
	class="flex flex-col gap-2 rounded-lg border border-border bg-bg-elevated p-4 shadow-sm"
	data-chart-container
	data-status={status}
>
	<div class="flex items-center justify-between">
		<span class="text-micro font-medium tracking-wider text-fg-muted uppercase">
			{field.label}
		</span>
		{#if latestValue !== null}
			<FieldValue value={latestValue} unit={field.unit} {precision} type="number" />
		{/if}
	</div>
	<div class="relative h-32 w-full">
		<canvas bind:this={canvas}></canvas>
	</div>
</div>
