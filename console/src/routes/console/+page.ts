import { fetchConsoleDashboard } from '#lib/dkoi/client.js';

export async function load({ fetch }: { fetch: typeof globalThis.fetch }) {
	return fetchConsoleDashboard(fetch);
}
