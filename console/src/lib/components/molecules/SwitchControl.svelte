<script lang="ts">
	import type { ControlField } from '#lib/types/control.js';
	import SwitchAtom from '../primitives/Switch.svelte';

	interface Props {
		field: ControlField;
		value: boolean;
		currentValue?: boolean;
		onCheckedChange: (value: boolean) => void;
		disabled?: boolean;
		pending?: boolean;
	}

	let {
		field,
		value,
		currentValue,
		onCheckedChange,
		disabled = false,
		pending = false
	}: Props = $props();
</script>

<div class="flex items-center justify-between">
	<span class="text-micro font-medium tracking-wider text-fg-muted uppercase">
		{field.label}
	</span>
	<div class="flex items-center gap-3">
		{#if pending}
			<div
				class="h-3 w-3 animate-spin rounded-full border-2 border-accent/30 border-t-accent"
			></div>
		{/if}
		{#if currentValue !== undefined && currentValue !== value}
			<span class="text-caption-sm text-fg-muted">
				<span class="text-fg-secondary">{currentValue ? 'ON' : 'OFF'}</span>
				<span class="mx-1 text-fg-disabled">→</span>
				<span class="text-accent">{value ? 'ON' : 'OFF'}</span>
			</span>
		{:else}
			<span class="w-8 text-center text-caption-sm font-medium text-fg-secondary tabular-nums">
				{value ? 'ON' : 'OFF'}
			</span>
		{/if}
		<SwitchAtom
			checked={value}
			disabled={disabled || pending}
			{onCheckedChange}
			label={field.label}
		/>
	</div>
</div>
