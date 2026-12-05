<script lang="ts">
	import { resolve } from '$app/paths';
	/* eslint svelte/no-navigation-without-resolve: "off" */

	import { API_CONFIG } from '#lib/config.js';
	import { consoleFeatureMatrix, isConsoleFeatureEnabled } from '#lib/features/matrix.js';
	import { connection, eventStream } from '#lib/stores/index.js';

	import type { PageProps } from './$types';

	let { data }: PageProps = $props();

	const enabledTransports = $derived(
		Object.entries(data.capabilities.transports)
			.filter(([, transport]) => transport.enabled)
			.map(([name]) => name)
	);

	const unavailableFeatures = $derived(
		Object.entries(consoleFeatureMatrix).filter(
			([, feature]) => !isConsoleFeatureEnabled(feature, data.capabilities)
		)
	);
</script>

<svelte:head>
	<title>Diagnostics | DKOI Console</title>
</svelte:head>

<div class="mb-10">
	<a
		href={resolve('/console')}
		class="text-caption-sm font-medium text-accent transition-colors hover:text-accent-hover"
	>
		Back to console
	</a>
	<h1 class="mt-4 font-display text-3xl leading-tight font-light tracking-tight text-fg-heading">
		Diagnostics
	</h1>
	<p class="mt-2 max-w-2xl text-body font-light text-fg-secondary">
		Runtime contract status from the connected dkoi backend.
	</p>
</div>

<section class="grid gap-4 sm:grid-cols-2 lg:grid-cols-4" aria-label="Runtime summary">
	<div class="rounded-lg border border-border bg-bg-elevated p-5 shadow-sm">
		<span class="text-micro font-medium tracking-[0.04em] text-fg-muted uppercase"> Backend </span>
		<p class="mt-2 font-mono text-h3 font-light tracking-tabular text-fg-heading tabular-nums">
			{data.capabilities.version}
		</p>
	</div>
	<div class="rounded-lg border border-border bg-bg-elevated p-5 shadow-sm">
		<span class="text-micro font-medium tracking-[0.04em] text-fg-muted uppercase">
			Console API
		</span>
		<p class="mt-2 font-mono text-h3 font-light tracking-tabular text-fg-heading tabular-nums">
			{data.capabilities.consoleApiVersion ?? 'unknown'}
		</p>
	</div>
	<div class="rounded-lg border border-border bg-bg-elevated p-5 shadow-sm">
		<span class="text-micro font-medium tracking-[0.04em] text-fg-muted uppercase">
			WebSocket
		</span>
		<p class="mt-2 text-h3 font-light text-fg-heading">{connection.status}</p>
	</div>
	<div class="rounded-lg border border-border bg-bg-elevated p-5 shadow-sm">
		<span class="text-micro font-medium tracking-[0.04em] text-fg-muted uppercase">
			Last Event
		</span>
		<p class="mt-2 font-mono text-h3 font-light tracking-tabular text-fg-heading tabular-nums">
			{eventStream.lastMessageAt
				? new Date(eventStream.lastMessageAt).toLocaleTimeString()
				: 'none'}
		</p>
	</div>
</section>

<section class="mt-12 border-t border-border pt-10" aria-label="Contracts">
	<h2 class="text-h3 font-light tracking-tight text-fg-heading">Contracts</h2>
	<div class="mt-5 overflow-hidden rounded-lg border border-border bg-bg-elevated shadow-sm">
		<table class="w-full text-sm">
			<thead class="border-b border-border-subtle bg-bg-surface text-left">
				<tr>
					<th class="px-4 py-3 text-micro font-medium tracking-[0.04em] text-fg-muted uppercase">
						Contract
					</th>
					<th class="px-4 py-3 text-micro font-medium tracking-[0.04em] text-fg-muted uppercase">
						Hash
					</th>
					<th class="px-4 py-3 text-micro font-medium tracking-[0.04em] text-fg-muted uppercase">
						Surface
					</th>
				</tr>
			</thead>
			<tbody>
				<tr class="border-b border-border-subtle">
					<td class="px-4 py-3 text-fg-heading">OpenAPI</td>
					<td class="px-4 py-3 font-mono text-caption-sm text-fg-secondary">
						{data.contractHashes.openapi}
					</td>
					<td class="px-4 py-3 font-mono text-caption-sm text-fg-secondary">
						{data.contractStats.openapiPaths} paths
					</td>
				</tr>
				<tr>
					<td class="px-4 py-3 text-fg-heading">AsyncAPI</td>
					<td class="px-4 py-3 font-mono text-caption-sm text-fg-secondary">
						{data.contractHashes.asyncapi}
					</td>
					<td class="px-4 py-3 font-mono text-caption-sm text-fg-secondary">
						{data.contractStats.asyncapiChannels} channels,
						{data.contractStats.asyncapiSchemas} schemas
					</td>
				</tr>
			</tbody>
		</table>
	</div>
</section>

<section class="mt-12 border-t border-border pt-10" aria-label="Capabilities">
	<div class="grid gap-8 lg:grid-cols-[1fr_1fr]">
		<div>
			<h2 class="text-h3 font-light tracking-tight text-fg-heading">Feature Matrix</h2>
			<div class="mt-5 overflow-hidden rounded-lg border border-border bg-bg-elevated shadow-sm">
				<table class="w-full text-sm">
					<tbody>
						{#each Object.entries(consoleFeatureMatrix) as [key, feature] (key)}
							<tr class="border-b border-border-subtle last:border-b-0">
								<td class="px-4 py-3 text-fg-heading">{feature.label}</td>
								<td class="px-4 py-3">
									<span
										class="rounded-sm px-2 py-1 text-caption-sm font-medium {isConsoleFeatureEnabled(
											feature,
											data.capabilities
										)
											? 'bg-success-subtle text-success-text'
											: 'bg-warning-subtle text-warning-text'}"
									>
										{isConsoleFeatureEnabled(feature, data.capabilities)
											? 'enabled'
											: 'unavailable'}
									</span>
								</td>
								<td class="px-4 py-3 font-mono text-caption-sm text-fg-secondary">
									{#if isConsoleFeatureEnabled(feature, data.capabilities)}
										<a
											href={resolve(feature.route as '/')}
											class="text-accent transition-colors hover:text-accent-hover"
										>
											{feature.route}
										</a>
									{:else}
										{feature.route}
									{/if}
								</td>
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
			{#if unavailableFeatures.length > 0}
				<p class="mt-3 text-caption-sm text-fg-muted">
					Unavailable console features are hidden or shown disabled until dkoi reports support.
				</p>
			{/if}
		</div>

		<div>
			<h2 class="text-h3 font-light tracking-tight text-fg-heading">Transports</h2>
			<div class="mt-5 rounded-lg border border-border bg-bg-elevated p-5 shadow-sm">
				<dl class="grid gap-4">
					<div>
						<dt class="text-micro font-medium tracking-[0.04em] text-fg-muted uppercase">
							API Base
						</dt>
						<dd class="mt-1 font-mono text-caption-sm break-all text-fg-secondary">
							{API_CONFIG.baseUrl}
						</dd>
					</div>
					<div>
						<dt class="text-micro font-medium tracking-[0.04em] text-fg-muted uppercase">
							Connected
						</dt>
						<dd class="mt-1 font-mono text-caption-sm text-fg-secondary">
							{enabledTransports.length ? enabledTransports.join(', ') : 'none'}
						</dd>
					</div>
					<div>
						<dt class="text-micro font-medium tracking-[0.04em] text-fg-muted uppercase">
							Protocol Maps
						</dt>
						<dd class="mt-1 font-mono text-caption-sm text-fg-secondary">
							{data.protocols.devices.length} devices
						</dd>
					</div>
					<div>
						<dt class="text-micro font-medium tracking-[0.04em] text-fg-muted uppercase">
							Event Buffer
						</dt>
						<dd class="mt-1 font-mono text-caption-sm text-fg-secondary">
							{eventStream.events.length} events,
							{eventStream.unknownEvents.length} unknown
						</dd>
					</div>
				</dl>
			</div>
		</div>
	</div>
</section>
