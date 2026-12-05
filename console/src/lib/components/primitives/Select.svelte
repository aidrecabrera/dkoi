<script lang="ts">
	import { Select } from 'bits-ui';

	interface SelectItem {
		value: string;
		label: string;
		disabled?: boolean;
	}

	interface Props {
		value?: string;
		items: SelectItem[];
		placeholder?: string;
		disabled?: boolean;
		onValueChange?: (value: string) => void;
	}

	let {
		value = $bindable(''),
		items,
		placeholder = 'Select...',
		disabled = false,
		onValueChange
	}: Props = $props();

	const selectedLabel = $derived(items.find((i) => i.value === value)?.label);
</script>

<Select.Root type="single" bind:value {disabled} {onValueChange}>
	<Select.Trigger
		class="inline-flex h-8 w-full items-center justify-between rounded-sm border border-border bg-bg-elevated px-3 text-body font-normal text-fg-heading transition-colors hover:border-border-strong focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg-app focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-50 data-[placeholder]:text-fg-muted"
	>
		<span class="truncate">{selectedLabel ?? placeholder}</span>
		<svg
			class="ml-2 h-4 w-4 shrink-0 text-fg-muted"
			viewBox="0 0 24 24"
			fill="none"
			stroke="currentColor"
			stroke-width="2"
			stroke-linecap="round"
			stroke-linejoin="round"
		>
			<path d="m6 9 6 6 6-6" />
		</svg>
	</Select.Trigger>
	<Select.Portal>
		<Select.Content
			class="z-[50] w-[var(--bits-select-anchor-width)] min-w-[var(--bits-select-anchor-width)] rounded-lg border border-border bg-bg-elevated p-1 shadow-xl focus-visible:outline-none"
		>
			<Select.Viewport class="max-h-60 overflow-auto p-0.5">
				{#each items as item (item.value)}
					<Select.Item
						value={item.value}
						label={item.label}
						disabled={item.disabled}
						class="relative flex h-8 w-full cursor-pointer items-center rounded-sm px-2 text-body font-normal text-fg-primary transition-colors outline-none select-none data-[disabled]:pointer-events-none data-[disabled]:opacity-50 data-[highlighted]:bg-bg-hover"
					>
						{#snippet children({ selected })}
							<span class="flex-1 truncate">{item.label}</span>
							{#if selected}
								<svg
									class="ml-2 h-3.5 w-3.5 text-accent"
									viewBox="0 0 24 24"
									fill="none"
									stroke="currentColor"
									stroke-width="2"
									stroke-linecap="round"
									stroke-linejoin="round"
								>
									<path d="M5 13l4 4L19 7" />
								</svg>
							{/if}
						{/snippet}
					</Select.Item>
				{/each}
			</Select.Viewport>
		</Select.Content>
	</Select.Portal>
</Select.Root>
