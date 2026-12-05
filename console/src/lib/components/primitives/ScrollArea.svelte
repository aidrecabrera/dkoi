<script lang="ts">
	import { ScrollArea } from 'bits-ui';
	import type { Snippet } from 'svelte';

	interface Props {
		orientation?: 'vertical' | 'horizontal' | 'both';
		viewportClasses?: string;
		children: Snippet;
	}

	let { orientation = 'vertical', viewportClasses, children }: Props = $props();

	function scrollbar(orient: 'vertical' | 'horizontal') {
		const isVertical = orient === 'vertical';
		return `flex touch-none select-none rounded-full ${isVertical ? 'h-full w-2 border-l border-l-transparent p-px' : 'h-2 w-full flex-col border-t border-t-transparent p-px'}`;
	}
</script>

<ScrollArea.Root type="scroll" class="relative overflow-hidden">
	<ScrollArea.Viewport class={viewportClasses}>
		{@render children()}
	</ScrollArea.Viewport>
	{#if orientation === 'vertical' || orientation === 'both'}
		<ScrollArea.Scrollbar orientation="vertical" class={scrollbar('vertical')}>
			<ScrollArea.Thumb class="relative flex-1 rounded-full bg-border-strong" />
		</ScrollArea.Scrollbar>
	{/if}
	{#if orientation === 'horizontal' || orientation === 'both'}
		<ScrollArea.Scrollbar orientation="horizontal" class={scrollbar('horizontal')}>
			<ScrollArea.Thumb class="relative flex-1 rounded-full bg-border-strong" />
		</ScrollArea.Scrollbar>
	{/if}
	<ScrollArea.Corner />
</ScrollArea.Root>
