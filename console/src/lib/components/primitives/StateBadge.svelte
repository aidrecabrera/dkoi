<script lang="ts">
	interface Props {
		status: 'online' | 'offline' | 'stale' | 'fault';
		size?: 'sm' | 'md';
		pulse?: boolean;
		label?: string;
	}

	let { status, size = 'md', pulse = false, label }: Props = $props();

	const dotSize = $derived(size === 'sm' ? 'h-1.5 w-1.5' : 'h-2 w-2');

	const colorClass = $derived.by(() => {
		switch (status) {
			case 'online':
				return 'bg-success';
			case 'stale':
				return 'bg-warning';
			case 'fault':
				return 'bg-danger';
			default:
				return 'bg-fg-disabled';
		}
	});
</script>

<span class="inline-flex items-center gap-1.5" data-status={status} role="status">
	<span class="{dotSize} rounded-full {colorClass} {pulse ? 'animate-pulse' : ''}" data-status-dot
	></span>
	{#if label}
		<span class="text-caption-sm font-normal text-fg-secondary">{label}</span>
	{/if}
</span>
