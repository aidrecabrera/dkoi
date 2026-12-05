<script lang="ts">
	import { resolve } from '$app/paths';
	/* eslint svelte/no-navigation-without-resolve: "off" */

	import type { PageProps } from './$types';
	import DeviceDetail from '#lib/components/widgets/DeviceDetail.svelte';

	let { data }: PageProps = $props();
</script>

<svelte:head>
	<title>{data.device.name} | DKOI Console</title>
</svelte:head>

<div class="mx-auto w-full max-w-[1080px]">
	<a
		href={resolve('/')}
		class="group decoration-none mb-6 inline-flex items-center gap-1.5 text-link font-normal text-accent transition-colors hover:text-accent-hover"
	>
		<svg
			class="duration-normal h-3.5 w-3.5 transition-transform group-hover:-translate-x-0.5"
			viewBox="0 0 24 24"
			fill="none"
			stroke="currentColor"
			stroke-width="2"
			stroke-linecap="round"
			stroke-linejoin="round"
		>
			<path d="m15 18-6-6 6-6" />
		</svg>
		Devices
	</a>

	<DeviceDetail
		device={data.device}
		telemetryFields={data.telemetryFields}
		controlFields={data.controlFields}
		initialReadings={data.readings}
	/>
</div>
