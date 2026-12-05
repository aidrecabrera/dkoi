import { fetchConsoleDevice } from '#lib/dkoi/client.js';

export async function load({
	params,
	fetch
}: {
	params: { id: string };
	fetch: typeof globalThis.fetch;
}) {
	return fetchConsoleDevice(params.id, undefined, fetch);
}
