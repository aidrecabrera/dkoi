<script lang="ts">
	interface Props {
		value: string | number | boolean | null;
		unit?: string;
		precision?: number;
		type?: 'string' | 'number' | 'boolean';
		size?: 'default' | 'hero';
	}

	let { value, unit, precision, type = 'number', size = 'default' }: Props = $props();

	const displayValue = $derived.by(() => {
		if (value === null || value === undefined) return '—';
		if (type === 'boolean') return value ? 'ON' : 'OFF';
		if (type === 'number' && precision !== undefined) {
			return Number(value).toFixed(precision);
		}
		return String(value);
	});

	const isNumeric = $derived(type === 'number');

	const valueClass = $derived.by(() => {
		if (!isNumeric) return 'text-body font-light text-fg-heading';
		if (size === 'hero') {
			return 'font-mono text-[length:var(--text-h2)] font-light tabular-nums tracking-[var(--tracking-h2)] leading-[var(--leading-subheading)] text-fg-heading';
		}
		return 'font-mono text-body font-light tabular-nums tracking-tabular text-fg-heading';
	});

	const unitClass = $derived(
		size === 'hero'
			? 'text-body font-light text-fg-muted'
			: 'text-caption-sm font-light text-fg-muted'
	);
</script>

<span class="inline-flex items-baseline gap-1.5" data-telemetry-value>
	<span class={valueClass}>
		{displayValue}
	</span>
	{#if unit}
		<span class={unitClass}>{unit}</span>
	{/if}
</span>
