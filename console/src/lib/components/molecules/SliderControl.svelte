<script lang="ts">
	import type { ControlField } from '#lib/types/control.js';
	import SliderAtom from '../primitives/Slider.svelte';
	import FieldValue from '../primitives/FieldValue.svelte';

	interface Props {
		field: ControlField;
		value: number;
		currentValue?: number;
		onCommit: (value: number) => void;
		disabled?: boolean;
		pending?: boolean;
	}

	let { field, value, currentValue, onCommit, disabled = false, pending = false }: Props = $props();

	const showCurrentTarget = $derived(currentValue !== undefined && currentValue !== value);
</script>

<div class="flex flex-col gap-3">
	<div class="flex items-center justify-between">
		<span class="text-micro font-medium tracking-wider text-fg-muted uppercase">
			{field.label}
		</span>
		<div class="flex items-center gap-2">
			{#if pending}
				<div
					class="h-3 w-3 animate-spin rounded-full border-2 border-accent/30 border-t-accent"
				></div>
			{/if}
			<FieldValue {value} unit={field.unit} precision={field.precision} type="number" />
		</div>
	</div>

	{#if showCurrentTarget}
		<div class="flex items-center gap-2 text-caption-sm text-fg-muted">
			<span>Current:</span>
			<span class="font-mono text-fg-secondary tabular-nums"
				>{currentValue!.toFixed(field.precision ?? 0)}{field.unit ? ` ${field.unit}` : ''}</span
			>
			<span class="text-fg-disabled">→</span>
			<span class="font-mono text-accent tabular-nums"
				>{value.toFixed(field.precision ?? 0)}{field.unit ? ` ${field.unit}` : ''}</span
			>
		</div>
	{:else if currentValue !== undefined}
		<div class="text-caption-sm text-fg-muted">
			Current:
			<span class="font-mono text-fg-secondary tabular-nums"
				>{currentValue.toFixed(field.precision ?? 0)}{field.unit ? ` ${field.unit}` : ''}</span
			>
		</div>
	{/if}

	<SliderAtom
		{value}
		min={field.min ?? 0}
		max={field.max ?? 100}
		step={field.step}
		disabled={disabled || pending}
		label={field.label}
		onValueCommit={onCommit}
	/>
</div>
