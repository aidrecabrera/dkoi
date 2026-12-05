<script lang="ts">
	import DashboardPage from '../+page.svelte';

	import type { PageProps } from './$types';

	let { data }: PageProps = $props();

	const params = {};
</script>

<DashboardPage {data} {params} />
