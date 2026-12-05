<script lang="ts">
	import { Progress } from 'bits-ui';

	interface Props {
		value: number | null;
		max?: number;
		label?: string;
	}

	let { value, max = 100, label }: Props = $props();

	const isIndeterminate = $derived(value === null);
	const percentage = $derived(isIndeterminate ? 0 : (value! / max) * 100);
</script>

<Progress.Root
	{value}
	{max}
	aria-label={label}
	class="relative h-1 w-full overflow-hidden rounded-sm bg-bg-input"
>
	<div
		class="absolute inset-y-0 left-0 rounded-sm bg-accent"
		style="transform: translateX(-{100 - Math.min(100, Math.max(0, percentage))}%)"
		data-meter-fill
	></div>
</Progress.Root>

<style>
	@keyframes indeterminate-progress {
		0% {
			transform: translateX(-100%);
		}
		50% {
			transform: translateX(200%);
		}
		100% {
			transform: translateX(-100%);
		}
	}
	:global([data-state='indeterminate']) [data-meter-fill] {
		animation: indeterminate-progress 1.5s infinite ease-in-out;
		width: 33%;
	}
</style>
