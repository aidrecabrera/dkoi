import { describe, expect, it } from 'vitest';

import { CapabilitiesSchema, DkoiEventSchema, ProtocolMapSchema } from './validators';

describe('dkoi runtime validators', () => {
	it('accepts backend capabilities with transport metadata', () => {
		const parsed = CapabilitiesSchema.parse({
			version: '1.0.0',
			consoleApiVersion: '1.0.0',
			schemaVersion: 'dkoi.project/v1',
			features: {
				devices: true,
				scenarios: false,
				metrics: false,
				fileOutput: false,
				webhooks: false
			},
			runtime: {
				clock: 'realtime',
				tick: 1,
				scale: 1,
				seed: null
			},
			transports: {
				rest: { enabled: true, baseUrl: '/' },
				websocket: { enabled: true, events: '/events', deviceStream: '/devices/{id}/stream' },
				mqtt: { enabled: false, topicPrefix: 'dkoi', supportsControlTopics: true },
				file: { enabled: false },
				webhook: { enabled: false }
			},
			observability: { metrics: false, logs: 'text' },
			payloadFormats: ['json'],
			clockModes: ['realtime']
		});

		expect(parsed.transports.websocket.enabled).toBe(true);
		expect(parsed.transports.mqtt.topicPrefix).toBe('dkoi');
		expect(parsed.runtime?.clock).toBe('realtime');
	});

	it('rejects unversioned backend events', () => {
		const result = DkoiEventSchema.safeParse({
			type: 'device.telemetry.updated',
			ts: '2026-05-09T12:00:00Z',
			deviceId: 'pump_01',
			payload: { telemetry: { pressure: 4.72 } }
		});

		expect(result.success).toBe(false);
	});

	it('preserves configured adapter maps for console protocol inspection', () => {
		const parsed = ProtocolMapSchema.parse({
			transports: {
				rest: { enabled: true },
				opcua: { enabled: true, namespace: 'urn:test' },
				modbus: { enabled: true },
				file: { enabled: true, path: 'telemetry.jsonl' },
				webhook: { enabled: true, url: 'https://example.test/hooks/dkoi' }
			},
			devices: [
				{
					deviceId: 'pump_01',
					rest: {
						deviceUrl: '/devices/pump_01',
						telemetryUrl: '/devices/pump_01/telemetry',
						alarmUrl: '/devices/pump_01/alarms',
						controlUrls: {}
					},
					websocket: { deviceStream: '/devices/pump_01/stream' },
					mqtt: {
						enabled: false,
						telemetryTopic: 'dkoi/pump_01/telemetry',
						controlTopics: {}
					},
					opcua: {
						nodes: [{ nodeId: 'nsu=urn:test;s=dkoi/pump_01', path: 'dkoi/pump_01' }]
					},
					modbus: {
						registers: [{ name: 'pressure', table: 'input_register', address: 30001 }]
					},
					kafka: {
						topics: [{ name: 'dkoi.pump_01.telemetry', direction: 'publish' }]
					},
					file: {
						enabled: true,
						path: 'telemetry.jsonl',
						recordFields: ['ts', 'device', 'telemetry']
					},
					webhook: {
						enabled: true,
						url: 'https://example.test/hooks/dkoi',
						deviceHeader: 'X-Dkoi-Device'
					}
				}
			]
		});

		expect(parsed.devices[0].opcua?.nodes[0].nodeId).toBe('nsu=urn:test;s=dkoi/pump_01');
		expect(parsed.devices[0].modbus?.registers[0].address).toBe(30001);
		expect(parsed.devices[0].file?.path).toBe('telemetry.jsonl');
	});
});
