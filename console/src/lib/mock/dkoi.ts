import {
	AsyncApiDocumentSchema,
	CapabilitiesSchema,
	DkoiControlMapSchema,
	DkoiControlResultSchema,
	DkoiDeviceListSchema,
	DkoiDeviceSchema,
	JsonObjectSchema,
	ProtocolMapSchema,
	ClockStatusSchema,
	ScenarioDocumentSchema,
	ScenarioStatusSchema
} from '#lib/dkoi/validators.js';

import type {
	AsyncApiDocument,
	Capabilities,
	DkoiControl,
	DkoiDevice,
	JsonObject,
	ProtocolMap,
	ClockStatus,
	ScenarioDocument,
	ScenarioStatus
} from '#lib/dkoi/validators.js';

const demoDevices = {
	demo_pump_01: {
		id: 'demo_pump_01',
		metadata: {
			kind: 'pump',
			site: 'demo_plant',
			area: 'utilities',
			tags: ['demo', 'pump']
		},
		telemetry: {
			pressure: 4.72,
			flow_rate: 126.4,
			running: true,
			mode: 'auto'
		},
		alarms: {
			high_pressure: {
				active: false,
				severity: 'warning',
				condition: 'pressure > 8'
			}
		}
	},
	demo_hvac_01: {
		id: 'demo_hvac_01',
		metadata: {
			kind: 'hvac',
			site: 'demo_plant',
			area: 'warehouse',
			tags: ['demo', 'environment']
		},
		telemetry: {
			zone_temperature: 22.4,
			humidity: 45.2,
			occupied: true,
			mode: 'cooling'
		},
		alarms: {}
	}
} as Record<string, DkoiDevice>;

const demoControls = {
	demo_pump_01: {
		set_pressure: {
			type: 'float',
			targets: 'pressure',
			min: 0,
			max: 10
		},
		running: {
			type: 'boolean',
			targets: 'running'
		}
	},
	demo_hvac_01: {
		mode: {
			type: 'enum',
			targets: 'mode',
			allowed: ['off', 'heating', 'cooling', 'auto']
		}
	}
} as Record<string, Record<string, DkoiControl>>;

const capabilities = CapabilitiesSchema.parse({
	version: 'demo',
	consoleApiVersion: '1.0.0',
	schemaVersion: 'dkoi.project/v1',
	features: {
		devices: true,
		telemetry: true,
		controls: true,
		alarms: true,
		scenarios: false,
		schemas: true,
		contracts: true,
		metrics: false,
		fileOutput: false,
		webhooks: false,
		protocolInspector: true
	},
	runtime: {
		clock: 'realtime',
		tick: 1,
		scale: 1,
		seed: null
	},
	transports: {
		rest: { enabled: true, baseUrl: '/' },
		websocket: {
			enabled: false,
			events: '/events',
			deviceStream: '/devices/{id}/stream'
		},
		mqtt: {
			enabled: false,
			topicPrefix: 'dkoi',
			supportsControlTopics: true
		},
		opcua: { enabled: false },
		modbus: { enabled: false },
		kafka: { enabled: false, topicPrefix: 'dkoi', format: 'json' },
		file: { enabled: false },
		webhook: { enabled: false }
	},
	docs: {
		openapi: true,
		asyncapi: true
	},
	observability: {
		metrics: false,
		logs: 'text'
	},
	payloadFormats: ['json'],
	clockModes: ['realtime']
});

const asyncapi = AsyncApiDocumentSchema.parse({
	channels: {
		'/events': {},
		'/devices/{deviceId}/stream': {}
	},
	components: {
		schemas: {
			DemoPump01TelemetryPayload: {
				type: 'object',
				properties: {
					pressure: { type: 'number', 'x-unit': 'bar' },
					flow_rate: { type: 'number', 'x-unit': 'L/min' },
					running: { type: 'boolean' },
					mode: { type: 'string', enum: ['manual', 'auto'] }
				}
			},
			DemoHvac01TelemetryPayload: {
				type: 'object',
				properties: {
					zone_temperature: { type: 'number', 'x-unit': 'C' },
					humidity: { type: 'number', 'x-unit': '%' },
					occupied: { type: 'boolean' },
					mode: { type: 'string', enum: ['off', 'heating', 'cooling', 'auto'] }
				}
			}
		}
	},
	'x-dkoi': {
		devices: [
			{
				id: 'demo_pump_01',
				kind: 'pump',
				site: 'demo_plant',
				area: 'utilities',
				tags: ['demo', 'pump'],
				telemetry: ['pressure', 'flow_rate', 'running', 'mode'],
				controls: ['set_pressure', 'running'],
				alarms: ['high_pressure']
			},
			{
				id: 'demo_hvac_01',
				kind: 'hvac',
				site: 'demo_plant',
				area: 'warehouse',
				tags: ['demo', 'environment'],
				telemetry: ['zone_temperature', 'humidity', 'occupied', 'mode'],
				controls: ['mode'],
				alarms: []
			}
		]
	}
});

const protocols = ProtocolMapSchema.parse({
	transports: capabilities.transports,
	devices: Object.keys(demoDevices).map((deviceId) => ({
		deviceId,
		rest: {
			deviceUrl: `/devices/${deviceId}`,
			telemetryUrl: `/devices/${deviceId}/telemetry`,
			alarmUrl: `/devices/${deviceId}/alarms`,
			controlUrls: Object.fromEntries(
				Object.keys(demoControls[deviceId] ?? {}).map((control) => [
					control,
					`/devices/${deviceId}/controls/${control}`
				])
			)
		},
		websocket: {
			deviceStream: `/devices/${deviceId}/stream`
		},
		mqtt: {
			enabled: false,
			telemetryTopic: `dkoi/${deviceId}/telemetry`,
			controlTopics: Object.fromEntries(
				Object.keys(demoControls[deviceId] ?? {}).map((control) => [
					control,
					`dkoi/${deviceId}/controls/${control}/set`
				])
			)
		},
		opcua: {
			nodes: [
				{
					nodeId: `nsu=urn:dkoi;s=dkoi/${deviceId}`,
					path: `dkoi/${deviceId}`,
					browseName: deviceId,
					nodeClass: 'object',
					source: 'device'
				}
			]
		},
		modbus: {
			registers: Object.keys(demoDevices[deviceId]?.telemetry ?? {}).map((name, index) => ({
				name,
				path: `${deviceId}.${name}`,
				kind: 'telemetry',
				table: 'input_register',
				address: 30001 + index,
				dataType: 'float',
				access: 'read'
			}))
		},
		kafka: {
			topics: [
				{
					name: `dkoi.${deviceId}.telemetry`,
					direction: 'publish',
					key: deviceId,
					payloadFormat: 'json',
					fields: Object.keys(demoDevices[deviceId]?.telemetry ?? []),
					controls: []
				}
			]
		},
		file: {
			enabled: false,
			path: '',
			format: 'jsonl',
			includeMetadata: false,
			recordFields: ['ts', 'device', 'telemetry']
		},
		webhook: {
			enabled: false,
			url: '',
			includeMetadata: false,
			headerNames: [],
			deviceHeader: 'X-Dkoi-Device'
		}
	}))
});

const scenarios = ScenarioDocumentSchema.parse({
	enabled: false,
	active: null,
	elapsed: 0,
	scenarios: [],
	status: {
		enabled: false,
		active: null,
		elapsed: 0,
		appliedSteps: 0,
		totalSteps: 0,
		assertionsComplete: true,
		assertionsPassed: true,
		assertions: []
	}
});

export async function listDevices(): Promise<string[]> {
	return DkoiDeviceListSchema.parse(Object.keys(demoDevices));
}

export async function getCapabilities(): Promise<Capabilities> {
	return capabilities;
}

export async function getDevice(id: string): Promise<DkoiDevice> {
	return DkoiDeviceSchema.parse(demoDevices[id]);
}

export async function getControls(id: string): Promise<Record<string, DkoiControl>> {
	return DkoiControlMapSchema.parse(demoControls[id] ?? {});
}

export async function getAsyncApi(): Promise<AsyncApiDocument> {
	return asyncapi;
}

export async function getOpenApi(): Promise<JsonObject> {
	return JsonObjectSchema.parse({
		openapi: '3.1.0',
		info: { title: 'dkoi demo', version: 'demo' },
		paths: {
			'/devices': {},
			'/capabilities': {},
			'/protocols': {},
			'/scenarios': {}
		}
	});
}

export async function getProtocols(): Promise<ProtocolMap> {
	return protocols;
}

export async function getScenarios(): Promise<ScenarioDocument> {
	return scenarios;
}

export async function startScenario(): Promise<ScenarioStatus> {
	return ScenarioStatusSchema.parse(scenarios.status);
}

export async function resetScenario(): Promise<ScenarioStatus> {
	return ScenarioStatusSchema.parse(scenarios.status);
}

export async function getScenarioStatus(): Promise<ScenarioStatus> {
	return ScenarioStatusSchema.parse(scenarios.status);
}

// the demo has no simulation clock to move: it reports a paused manual clock
const clock = ClockStatusSchema.parse({
	mode: 'manual',
	tick: 0,
	tickInterval: 1,
	elapsed: 0,
	paused: true
});

export async function getClock(): Promise<ClockStatus> {
	return clock;
}

export const advanceClock = getClock;
export const pauseClock = getClock;
export const resumeClock = getClock;

export async function startFault(): Promise<ScenarioStatus> {
	return getScenarioStatus();
}

export async function sendControl() {
	return DkoiControlResultSchema.parse({ ok: true, status: 'accepted' });
}
