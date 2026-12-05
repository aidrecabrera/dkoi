<script lang="ts">
	import { resolve } from '$app/paths';
	/* eslint svelte/no-navigation-without-resolve: "off" */

	import type { PageProps } from './$types';

	let { data }: PageProps = $props();
</script>

<svelte:head>
	<title>Schemas | DKOI Console</title>
</svelte:head>

<div class="mb-10">
	<a
		href={resolve('/console')}
		class="text-caption-sm font-medium text-accent transition-colors hover:text-accent-hover"
	>
		Back to console
	</a>
	<h1 class="mt-4 font-display text-3xl leading-tight font-light tracking-tight text-fg-heading">
		Schemas
	</h1>
	<p class="mt-2 max-w-2xl text-body font-light text-fg-secondary">
		Schema inventory from the dkoi AsyncAPI contract.
	</p>
</div>

{#if !data.capabilities.features.schemas}
	<section
		class="rounded-lg border border-border bg-bg-elevated p-6 shadow-sm"
		aria-label="Schema support"
	>
		<h2 class="text-h3 font-light tracking-tight text-fg-heading">
			Schema support is not enabled.
		</h2>
		<p class="mt-2 text-caption-sm text-fg-muted">
			The console will render schema metadata when dkoi reports support.
		</p>
	</section>
{:else}
	<section class="grid gap-8 lg:grid-cols-[1fr_1fr]" aria-label="Schema inventory">
		<div>
			<h2 class="text-h3 font-light tracking-tight text-fg-heading">Devices</h2>
			<div class="mt-5 overflow-hidden rounded-lg border border-border bg-bg-elevated shadow-sm">
				<table class="w-full text-sm">
					<thead class="border-b border-border-subtle bg-bg-surface text-left">
						<tr>
							<th
								class="px-4 py-3 text-micro font-medium tracking-[0.04em] text-fg-muted uppercase"
							>
								Device
							</th>
							<th
								class="px-4 py-3 text-micro font-medium tracking-[0.04em] text-fg-muted uppercase"
							>
								Telemetry
							</th>
							<th
								class="px-4 py-3 text-micro font-medium tracking-[0.04em] text-fg-muted uppercase"
							>
								Controls
							</th>
						</tr>
					</thead>
					<tbody>
						{#each data.devices as device (device.id)}
							<tr class="border-b border-border-subtle last:border-b-0">
								<td class="px-4 py-3 font-mono text-caption-sm text-fg-heading">{device.id}</td>
								<td class="px-4 py-3 font-mono text-caption-sm text-fg-secondary">
									{device.telemetry?.length ?? 0}
								</td>
								<td class="px-4 py-3 font-mono text-caption-sm text-fg-secondary">
									{device.controls?.length ?? 0}
								</td>
							</tr>
						{/each}
					</tbody>
				</table>
			</div>
		</div>

		<div>
			<h2 class="text-h3 font-light tracking-tight text-fg-heading">Contract Schemas</h2>
			<div class="mt-5 rounded-lg border border-border bg-bg-elevated p-5 shadow-sm">
				{#if data.schemas.length === 0}
					<p class="text-caption-sm text-fg-muted">No schemas reported.</p>
				{:else}
					<ul class="grid gap-2">
						{#each data.schemas as schema (schema)}
							<li class="font-mono text-caption-sm text-fg-secondary">{schema}</li>
						{/each}
					</ul>
				{/if}
			</div>
		</div>
	</section>
{/if}
