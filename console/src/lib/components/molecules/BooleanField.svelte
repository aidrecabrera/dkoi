<script lang="ts">
	import type { TelemetryField } from '#lib/types/telemetry.js';
	import StateBadge from '../primitives/StateBadge.svelte';

	interface Props {
		field: TelemetryField;
		value: boolean;
	}

	let { field, value }: Props = $props();
</script>

<div class="flex flex-col gap-2.5 rounded-lg border border-border bg-bg-elevated p-4 shadow-sm">
	<span class="text-micro font-medium tracking-wider text-fg-muted uppercase">
		{field.label}
	</span>
	<div class="flex h-8 items-center">
		<StateBadge status={value ? 'online' : 'offline'} label={value ? 'ON' : 'OFF'} />
	</div>
</div>
