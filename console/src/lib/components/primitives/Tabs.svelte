<script lang="ts">
	import { Tabs } from 'bits-ui';
	import type { Snippet } from 'svelte';

	interface Tab {
		value: string;
		label: string;
	}

	interface Props {
		tabs: Tab[];
		value?: string;
		onValueChange?: (value: string) => void;
		activationMode?: 'automatic' | 'manual';
		content: Record<string, Snippet>;
	}

	let {
		tabs,
		value = $bindable(''),
		onValueChange,
		activationMode = 'manual',
		content
	}: Props = $props();
</script>

<Tabs.Root bind:value {onValueChange} {activationMode}>
	<Tabs.List class="flex border-b border-border">
		{#each tabs as tab (tab.value)}
			<Tabs.Trigger
				value={tab.value}
				class="relative px-4 py-2.5 text-btn-sm font-normal transition-colors after:absolute after:right-0 after:bottom-0 after:left-0 after:h-[2px] after:bg-accent after:transition-opacity focus-visible:ring-2 focus-visible:ring-accent focus-visible:outline-none data-[state=active]:text-fg-heading data-[state=active]:after:opacity-100 data-[state=inactive]:text-fg-muted data-[state=inactive]:after:opacity-0 data-[state=inactive]:hover:text-fg-secondary"
			>
				{tab.label}
			</Tabs.Trigger>
		{/each}
	</Tabs.List>
	{#each tabs as tab (tab.value)}
		{#if content[tab.value]}
			<Tabs.Content value={tab.value} class="pt-5">
				{@render content[tab.value]()}
			</Tabs.Content>
		{/if}
	{/each}
</Tabs.Root>
