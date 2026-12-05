<script lang="ts">
	import type { ControlField } from '#lib/types/control.js';
	import ToggleGroupAtom from '../primitives/ToggleGroup.svelte';

	interface Props {
		field: ControlField;
		value: string;
		currentValue?: string;
		onValueChange: (value: string) => void;
		disabled?: boolean;
		pending?: boolean;
	}

	let {
		field,
		value,
		currentValue,
		onValueChange,
		disabled = false,
		pending = false
	}: Props = $props();

	const values = $derived((field.enumValues ?? []).map((v) => ({ value: v, label: v })));
</script>

<div class="flex flex-col gap-3">
	<div class="flex items-center justify-between">
		<span class="text-micro font-medium tracking-wider text-fg-muted uppercase">
			{field.label}
		</span>
		{#if pending}
			<div
				class="h-3 w-3 animate-spin rounded-full border-2 border-accent/30 border-t-accent"
			></div>
		{/if}
	</div>
	{#if currentValue !== undefined && currentValue !== value}
		<div class="text-caption-sm text-fg-muted">
			Current: <span class="text-fg-secondary">{currentValue}</span>
			<span class="mx-1 text-fg-disabled">→</span>
			<span class="text-accent">{value}</span>
		</div>
	{/if}
	<ToggleGroupAtom {value} {values} disabled={disabled || pending} {onValueChange} />
</div>
