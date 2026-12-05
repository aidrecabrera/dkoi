<script lang="ts">
	import type { TelemetryField } from '#lib/types/telemetry.js';
	import FieldValue from '../primitives/FieldValue.svelte';
	import MeterAtom from '../primitives/MeterAtom.svelte';

	interface Props {
		field: TelemetryField;
		value: number;
		quality: 'good' | 'uncertain' | 'bad' | null;
	}

	let { field, value, quality }: Props = $props();

	const variant = $derived.by(() => {
		if (quality === 'bad') return 'danger' as const;
		if (quality === 'uncertain') return 'warning' as const;
		return 'default' as const;
	});

	const qualityDotClass = $derived.by(() => {
		if (quality === 'bad') return 'bg-danger';
		if (quality === 'uncertain') return 'bg-warning';
		return 'bg-success';
	});
</script>

<div class="flex flex-col gap-2.5 rounded-lg border border-border bg-bg-elevated p-4 shadow-sm">
	<span class="text-micro font-medium tracking-wider text-fg-muted uppercase">
		{field.label}
	</span>
	<div class="flex items-baseline gap-2">
		<FieldValue {value} unit={field.unit} precision={field.precision} type="number" />
		{#if quality}
			<span
				class="inline-block h-1.5 w-1.5 shrink-0 rounded-full {qualityDotClass}"
				title="Quality: {quality}"
			></span>
		{/if}
	</div>
	<MeterAtom {value} min={field.min ?? 0} max={field.max ?? 100} {variant} />
</div>
