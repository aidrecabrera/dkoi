<script lang="ts">
	import { Popover } from 'bits-ui';
	import type { Snippet } from 'svelte';

	interface Props {
		open?: boolean;
		onOpenChange?: (open: boolean) => void;
		side?: 'top' | 'right' | 'bottom' | 'left';
		sideOffset?: number;
		openOnHover?: boolean;
		openDelay?: number;
		closeDelay?: number;
		trigger: Snippet;
		children: Snippet;
	}

	let {
		open = $bindable(false),
		onOpenChange,
		side = 'bottom',
		sideOffset = 8,
		openOnHover = false,
		openDelay,
		closeDelay,
		trigger,
		children
	}: Props = $props();
</script>

<Popover.Root bind:open {onOpenChange}>
	<Popover.Trigger {openOnHover} {openDelay} {closeDelay}>
		{@render trigger()}
	</Popover.Trigger>
	<Popover.Portal>
		<Popover.Content
			{side}
			{sideOffset}
			trapFocus={false}
			class="z-[50] rounded-lg border border-border bg-bg-elevated p-4 shadow-xl focus-visible:outline-none"
		>
			{@render children()}
		</Popover.Content>
	</Popover.Portal>
</Popover.Root>
