<script lang="ts">
	import { Separator } from 'bits-ui';

	interface Props {
		orientation?: 'horizontal' | 'vertical';
		decorative?: boolean;
	}

	let { orientation = 'horizontal', decorative = true }: Props = $props();
</script>

<Separator.Root
	{orientation}
	{decorative}
	class="shrink-0 bg-border data-[orientation=horizontal]:h-px data-[orientation=horizontal]:w-full data-[orientation=vertical]:h-full data-[orientation=vertical]:w-px"
/>
