<script lang="ts">
	import { resolve } from '$app/paths';
	/* eslint svelte/no-navigation-without-resolve: "off" */

	import type { PageProps } from './$types';

	let { data }: PageProps = $props();

	const names: Record<string, string> = {
		rest: 'REST',
		websocket: 'WebSocket',
		mqtt: 'MQTT',
		opcua: 'OPC UA',
		modbus: 'Modbus',
		kafka: 'Kafka',
		file: 'File output',
		webhook: 'Webhook'
	};

	const transport = $derived(data.capabilities.transports[data.adapter]);
	const name = $derived(names[data.adapter] ?? data.adapter);
	const rows = $derived.by(() =>
		data.protocols.devices.map((device) => ({
			deviceId: device.deviceId,
			values: protocolValues(data.adapter, device)
		}))
	);

	function protocolValues(adapter: string, device: (typeof data.protocols.devices)[number]) {
		if (adapter === 'rest') {
			return [
				['Device', device.rest.deviceUrl],
				['Telemetry', device.rest.telemetryUrl],
				['Alarms', device.rest.alarmUrl],
				...Object.entries(device.rest.controlUrls).map(([name, url]) => [`Control ${name}`, url])
			];
		}

		if (adapter === 'websocket') {
			return [['Device stream', device.websocket.deviceStream]];
		}

		if (adapter === 'mqtt') {
			return [
				['Telemetry topic', device.mqtt.telemetryTopic],
				...Object.entries(device.mqtt.controlTopics).map(([name, topic]) => [
					`Control ${name}`,
					topic
				])
			];
		}

		if (adapter === 'opcua') {
			return (
				device.opcua?.nodes
					.slice(0, 24)
					.map((node) => [
						node.path,
						[node.nodeId, node.access, node.dataType].filter(Boolean).join(' / ')
					]) ?? []
			);
		}

		if (adapter === 'modbus') {
			return (
				device.modbus?.registers.map((register) => [
					register.name,
					[register.table, `address ${register.address}`, register.access, register.dataType]
						.filter(Boolean)
						.join(' / ')
				]) ?? []
			);
		}

		if (adapter === 'kafka') {
			return (
				device.kafka?.topics.map((topic) => [
					topic.name,
					[
						topic.direction,
						topic.payloadFormat,
						[...(topic.fields ?? []), ...(topic.controls ?? [])].join(', ')
					]
						.filter(Boolean)
						.join(' / ')
				]) ?? []
			);
		}

		if (adapter === 'file') {
			return device.file
				? [
						['Output path', device.file.path || '(runtime path)'],
						['Format', device.file.format ?? 'jsonl'],
						['Metadata', device.file.includeMetadata ? 'included' : 'not included'],
						['Fields', (device.file.recordFields ?? []).join(', ')]
					]
				: [];
		}

		if (adapter === 'webhook') {
			return device.webhook
				? [
						['URL', device.webhook.url || '(runtime URL)'],
						['Device header', device.webhook.deviceHeader ?? 'X-Dkoi-Device'],
						['Metadata', device.webhook.includeMetadata ? 'included' : 'not included'],
						['Headers', device.webhook.headerNames?.join(', ') || 'none']
					]
				: [];
		}

		return [];
	}
</script>

<svelte:head>
	<title>{name} inspector | DKOI Console</title>
</svelte:head>

<div class="mb-10">
	<a
		href={resolve('/console')}
		class="text-caption-sm font-medium text-accent transition-colors hover:text-accent-hover"
	>
		Back to console
	</a>
	<h1 class="mt-4 font-display text-3xl leading-tight font-light tracking-tight text-fg-heading">
		{name} inspector
	</h1>
	<p class="mt-2 max-w-2xl text-body font-light text-fg-secondary">
		Protocol map reported by dkoi.
	</p>
</div>

{#if !transport?.enabled}
	<section
		class="rounded-lg border border-border bg-bg-elevated p-6 shadow-sm"
		aria-label="Protocol support"
	>
		<h2 class="text-h3 font-light tracking-tight text-fg-heading">
			{name} is not enabled.
		</h2>
		<p class="mt-2 text-caption-sm text-fg-muted">
			This adapter will appear here when dkoi reports it in /capabilities.
		</p>
	</section>
{:else}
	<section
		class="overflow-hidden rounded-lg border border-border bg-bg-elevated shadow-sm"
		aria-label="Protocol map"
	>
		<table class="w-full text-sm">
			<thead class="border-b border-border-subtle bg-bg-surface text-left">
				<tr>
					<th class="px-4 py-3 text-micro font-medium tracking-[0.04em] text-fg-muted uppercase">
						Device
					</th>
					<th class="px-4 py-3 text-micro font-medium tracking-[0.04em] text-fg-muted uppercase">
						Map
					</th>
				</tr>
			</thead>
			<tbody>
				{#each rows as row (row.deviceId)}
					<tr class="border-b border-border-subtle last:border-b-0">
						<td class="w-56 px-4 py-3 font-mono text-caption-sm text-fg-heading">
							{row.deviceId}
						</td>
						<td class="px-4 py-3">
							{#if row.values.length === 0}
								<span class="text-caption-sm text-fg-muted">
									No protocol map entries reported.
								</span>
							{:else}
								<dl class="grid gap-2">
									{#each row.values as [label, value] (label + value)}
										<div class="grid gap-1 sm:grid-cols-[12rem_1fr]">
											<dt class="text-caption-sm break-all text-fg-muted">{label}</dt>
											<dd class="font-mono text-caption-sm break-all text-fg-secondary">
												{value}
											</dd>
										</div>
									{/each}
								</dl>
							{/if}
						</td>
					</tr>
				{/each}
			</tbody>
		</table>
	</section>
{/if}
