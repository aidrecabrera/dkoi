import { dkoi } from '#lib/dkoi/client.js';

import type { PageLoad } from './$types';

export const load: PageLoad = async ({ fetch }) => {
	const [capabilities, protocols, openapi, asyncapi] = await Promise.all([
		dkoi.capabilities.get(fetch),
		dkoi.protocols.status(fetch),
		dkoi.contracts.openapi(fetch),
		dkoi.contracts.asyncapi(fetch)
	]);

	return {
		capabilities,
		protocols,
		contractHashes: {
			openapi: hashContract(openapi),
			asyncapi: hashContract(asyncapi)
		},
		contractStats: {
			openapiPaths: Object.keys((openapi.paths as Record<string, unknown> | undefined) ?? {})
				.length,
			asyncapiChannels: Object.keys(asyncapi.channels ?? {}).length,
			asyncapiSchemas: Object.keys(asyncapi.components?.schemas ?? {}).length
		}
	};
};

function hashContract(value: unknown) {
	const text = JSON.stringify(value);
	let hash = 0x811c9dc5;

	for (let index = 0; index < text.length; index += 1) {
		hash ^= text.charCodeAt(index);
		hash = Math.imul(hash, 0x01000193);
	}

	return (hash >>> 0).toString(16).padStart(8, '0');
}
