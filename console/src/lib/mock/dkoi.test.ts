import { describe, expect, it } from 'vitest';

import {
	getAsyncApi,
	getCapabilities,
	getControls,
	getDevice,
	getProtocols,
	listDevices,
	sendControl
} from './dkoi';

describe('mock dkoi client', () => {
	it('returns contract-valid demo payloads through the client boundary', async () => {
		const capabilities = await getCapabilities();
		const ids = await listDevices();
		const device = await getDevice(ids[0]);
		const controls = await getControls(ids[0]);
		const asyncapi = await getAsyncApi();
		const protocols = await getProtocols();
		const ack = await sendControl();

		expect(capabilities.features.devices).toBe(true);
		expect(ids.length).toBeGreaterThan(0);
		expect(device.id).toBe(ids[0]);
		expect(Object.keys(controls).length).toBeGreaterThan(0);
		expect(asyncapi['x-dkoi']?.devices?.length).toBe(ids.length);
		expect(protocols.devices.length).toBe(ids.length);
		expect(ack.ok).toBe(true);
	});
});
