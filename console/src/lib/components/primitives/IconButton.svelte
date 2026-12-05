<script lang="ts">
	import type { Snippet } from 'svelte';

	interface Props {
		onclick?: (e: MouseEvent) => void;
		disabled?: boolean;
		'aria-label': string;
		variant?: 'ghost' | 'subtle';
		children: Snippet;
	}

	let {
		onclick,
		disabled = false,
		'aria-label': ariaLabel,
		variant = 'ghost',
		children
	}: Props = $props();

	const baseClasses =
		'inline-flex items-center justify-center rounded-sm transition-colors focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg-app disabled:pointer-events-none disabled:opacity-50 active:scale-95';

	const variantClasses = $derived(
		variant === 'ghost'
			? 'h-8 w-8 text-fg-muted hover:bg-bg-hover hover:text-fg-secondary'
			: 'h-8 w-8 text-fg-secondary hover:bg-bg-hover'
	);
</script>

<button class="{baseClasses} {variantClasses}" {onclick} {disabled} aria-label={ariaLabel}>
	{@render children()}
</button>
