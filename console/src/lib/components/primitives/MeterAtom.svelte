<script lang="ts">
	import { Meter } from 'bits-ui';

	interface Props {
		value: number;
		min?: number;
		max?: number;
		label?: string;
		variant?: 'default' | 'success' | 'warning' | 'danger';
	}

	let { value, min = 0, max = 100, label, variant = 'default' }: Props = $props();

	const percentage = $derived(max > 0 ? ((value - min) / (max - min)) * 100 : 0);

	const fillClass = $derived.by(() => {
		if (variant === 'success') return 'bg-success';
		if (variant === 'warning') return 'bg-warning';
		if (variant === 'danger') return 'bg-danger';
		return 'bg-accent';
	});
</script>

<Meter.Root
	{value}
	{min}
	{max}
	aria-label={label}
	class="relative h-1.5 w-full overflow-hidden rounded-sm bg-bg-input"
>
	<div
		class="absolute inset-y-0 left-0 rounded-sm {fillClass}"
		style="transform: translateX(-{100 - Math.min(100, Math.max(0, percentage))}%)"
		data-meter-fill
	></div>
</Meter.Root>
