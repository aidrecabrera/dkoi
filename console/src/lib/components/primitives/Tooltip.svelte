<script lang="ts">
	import { Tooltip } from 'bits-ui';
	import type { Snippet } from 'svelte';

	interface Props {
		content: string;
		side?: 'top' | 'right' | 'bottom' | 'left';
		sideOffset?: number;
		delayDuration?: number;
		trigger: Snippet;
	}

	let { content, side = 'top', sideOffset = 6, delayDuration, trigger }: Props = $props();
</script>

<Tooltip.Root {delayDuration}>
	<Tooltip.Trigger>
		{@render trigger()}
	</Tooltip.Trigger>
	<Tooltip.Portal>
		<Tooltip.Content
			{side}
			{sideOffset}
			class="z-[50] rounded-sm border border-white/12 bg-brand-dark px-2.5 py-1.5 text-caption-sm font-normal text-white shadow-lg focus-visible:outline-none"
		>
			{content}
		</Tooltip.Content>
	</Tooltip.Portal>
</Tooltip.Root>
