import { dkoi } from '#lib/dkoi/client.js';

import type { PageLoad } from './$types';

export const load: PageLoad = async ({ fetch }) => {
	const [capabilities, asyncapi] = await Promise.all([
		dkoi.capabilities.get(fetch),
		dkoi.contracts.asyncapi(fetch)
	]);

	return {
		capabilities,
		devices: asyncapi['x-dkoi']?.devices ?? [],
		schemas: Object.keys(asyncapi.components?.schemas ?? {}).sort()
	};
};
