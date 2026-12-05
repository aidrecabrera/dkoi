import { error } from '@sveltejs/kit';
import { dkoi } from '#lib/dkoi/client.js';

import type { PageLoad } from './$types';

const knownAdapters = new Set([
	'rest',
	'websocket',
	'mqtt',
	'opcua',
	'modbus',
	'kafka',
	'file',
	'webhook'
]);

export const load: PageLoad = async ({ fetch, params }) => {
	const adapter = params.adapter.toLowerCase();
	if (!knownAdapters.has(adapter)) {
		error(404, `Unknown protocol adapter: ${params.adapter}`);
	}

	const [capabilities, protocols] = await Promise.all([
		dkoi.capabilities.get(fetch),
		dkoi.protocols.status(fetch)
	]);

	return {
		adapter,
		capabilities,
		protocols
	};
};
