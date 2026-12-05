<script lang="ts">
	import { Slider } from 'bits-ui';

	interface Props {
		value?: number;
		min?: number;
		max?: number;
		step?: number;
		disabled?: boolean;
		label?: string;
		onValueCommit?: (value: number) => void;
	}

	let {
		value = $bindable(0),
		min = 0,
		max = 100,
		step,
		disabled = false,
		label,
		onValueCommit
	}: Props = $props();
</script>

<Slider.Root
	type="single"
	bind:value
	{min}
	{max}
	{step}
	{disabled}
	{onValueCommit}
	aria-label={label}
	class="relative flex h-1.5 w-full touch-none items-center rounded-full bg-bg-input select-none"
>
	<Slider.Range class="absolute h-full rounded-full bg-accent" />
	<Slider.Thumb
		index={0}
		class="duration-fast block h-4 w-4 cursor-pointer rounded-full border border-border bg-bg-elevated shadow-sm transition-shadow ease-default hover:shadow-md focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg-app focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-50"
	/>
</Slider.Root>
