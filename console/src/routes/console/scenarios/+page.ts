import { dkoi } from '#lib/dkoi/client.js';

import type { PageLoad } from './$types';

export const load: PageLoad = async ({ fetch }) => {
	const [capabilities, scenarios, clock, ids] = await Promise.all([
		dkoi.capabilities.get(fetch),
		dkoi.scenarios.list(fetch),
		dkoi.clock.get(fetch),
		dkoi.devices.list(fetch)
	]);
	const devices = await Promise.all(
		ids.map(async (id) => ({
			id,
			telemetry: Object.keys((await dkoi.devices.get(id, fetch)).telemetry ?? {})
		}))
	);

	return { capabilities, scenarios, clock, devices };
};
