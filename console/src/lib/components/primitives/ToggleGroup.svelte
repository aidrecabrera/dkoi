<script lang="ts">
	import { ToggleGroup } from 'bits-ui';

	interface Props {
		value?: string;
		values: { value: string; label: string }[];
		disabled?: boolean;
		onValueChange?: (value: string) => void;
	}

	let { value = $bindable(''), values, disabled = false, onValueChange }: Props = $props();
</script>

<ToggleGroup.Root
	type="single"
	bind:value
	{disabled}
	{onValueChange}
	class="inline-flex h-8 items-center gap-0.5 rounded-sm border border-border bg-bg-surface p-0.5"
>
	{#each values as item (item.value)}
		<ToggleGroup.Item
			value={item.value}
			class="inline-flex h-7 items-center justify-center rounded-sm px-3 text-btn-sm font-normal transition-colors focus-visible:ring-2 focus-visible:ring-accent focus-visible:outline-none data-[state=off]:text-fg-muted data-[state=off]:hover:bg-bg-hover data-[state=off]:hover:text-fg-secondary data-[state=on]:bg-accent data-[state=on]:text-white"
		>
			{item.label}
		</ToggleGroup.Item>
	{/each}
</ToggleGroup.Root>
