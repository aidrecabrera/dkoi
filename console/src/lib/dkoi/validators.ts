import { z } from 'zod';

export const ConsoleErrorSchema = z.object({
	code: z.string(),
	message: z.string(),
	detail: z.unknown().optional()
});

export const JsonObjectSchema = z.record(z.string(), z.unknown());

export const DkoiAlarmStateSchema = z.object({
	active: z.boolean().optional(),
	severity: z.string().optional(),
	condition: z.string().optional()
});

export const DkoiDeviceSchema = z.object({
	id: z.string().min(1),
	metadata: z.record(z.string(), z.unknown()).optional(),
	telemetry: z.record(z.string(), z.unknown()).optional(),
	alarms: z.record(z.string(), DkoiAlarmStateSchema).optional()
});

export const DkoiDeviceListSchema = z.array(z.string().min(1));

export const DkoiControlSchema = z.object({
	type: z.string().optional(),
	targets: z.string().nullable().optional(),
	allowed: z.array(z.string()).nullable().optional(),
	min: z.number().nullable().optional(),
	max: z.number().nullable().optional()
});

export const DkoiControlMapSchema = z.record(z.string(), DkoiControlSchema);

export const DkoiControlResultSchema = z.object({
	ok: z.literal(true),
	status: z.literal('accepted').optional(),
	deviceId: z.string().optional(),
	control: z.string().optional(),
	value: z.unknown().optional()
});

const CapabilityTransportSchema = z
	.object({
		enabled: z.boolean()
	})
	.passthrough();

export const CapabilitiesSchema = z.object({
	version: z.string(),
	consoleApiVersion: z.string().optional(),
	schemaVersion: z.string(),
	features: z.record(z.string(), z.boolean()),
	runtime: z.record(z.string(), z.unknown()).optional(),
	transports: z.record(z.string(), CapabilityTransportSchema),
	docs: z.record(z.string(), z.unknown()).optional(),
	observability: z.record(z.string(), z.unknown()).optional(),
	payloadFormats: z.array(z.string()),
	clockModes: z.array(z.string())
});

const ProtocolOpcUaNodeSchema = z
	.object({
		nodeId: z.string(),
		path: z.string(),
		browseName: z.string().optional(),
		nodeClass: z.string().optional(),
		dataType: z.string().nullable().optional(),
		access: z.string().nullable().optional(),
		source: z.string().nullable().optional(),
		unit: z.string().nullable().optional()
	})
	.passthrough();

const ProtocolModbusRegisterSchema = z
	.object({
		name: z.string(),
		path: z.string().optional(),
		kind: z.string().optional(),
		table: z.string(),
		address: z.number(),
		dataType: z.string().optional(),
		unit: z.string().optional(),
		access: z.string().optional()
	})
	.passthrough();

const ProtocolKafkaTopicSchema = z
	.object({
		name: z.string(),
		direction: z.string(),
		key: z.string().optional(),
		payloadFormat: z.string().optional(),
		fields: z.array(z.string()).optional(),
		controls: z.array(z.string()).optional()
	})
	.passthrough();

const ProtocolDeviceMapSchema = z
	.object({
		deviceId: z.string(),
		rest: z
			.object({
				deviceUrl: z.string(),
				telemetryUrl: z.string(),
				alarmUrl: z.string(),
				controlUrls: z.record(z.string(), z.string())
			})
			.passthrough(),
		websocket: z
			.object({
				deviceStream: z.string()
			})
			.passthrough(),
		mqtt: z
			.object({
				enabled: z.boolean(),
				telemetryTopic: z.string(),
				controlTopics: z.record(z.string(), z.string())
			})
			.passthrough(),
		opcua: z
			.object({
				nodes: z.array(ProtocolOpcUaNodeSchema)
			})
			.passthrough()
			.optional(),
		modbus: z
			.object({
				registers: z.array(ProtocolModbusRegisterSchema)
			})
			.passthrough()
			.optional(),
		kafka: z
			.object({
				topics: z.array(ProtocolKafkaTopicSchema)
			})
			.passthrough()
			.optional(),
		file: z
			.object({
				enabled: z.boolean(),
				path: z.string(),
				format: z.string().optional(),
				includeMetadata: z.boolean().optional(),
				recordFields: z.array(z.string()).optional()
			})
			.passthrough()
			.optional(),
		webhook: z
			.object({
				enabled: z.boolean(),
				url: z.string(),
				timeout: z.unknown().optional(),
				includeMetadata: z.boolean().optional(),
				headerNames: z.array(z.string()).optional(),
				deviceHeader: z.string().optional()
			})
			.passthrough()
			.optional()
	})
	.passthrough();

export const ProtocolMapSchema = z.object({
	transports: z.record(z.string(), CapabilityTransportSchema),
	devices: z.array(ProtocolDeviceMapSchema)
});

const ScenarioStepSummarySchema = z.object({
	at: z.number(),
	name: z.string().nullable().optional(),
	actions: z.array(z.string())
});

const ScenarioTimelineStepSchema = ScenarioStepSummarySchema.extend({
	index: z.number().int().nonnegative(),
	applied: z.boolean()
});

const ScenarioFaultSchema = z.object({
	device: z.string(),
	kind: z.string(),
	field: z.string().nullable().optional(),
	startTick: z.number().int(),
	endTick: z.number().int()
});

const ScenarioObservationSchema = z.object({
	channel: z.string(),
	t: z.number(),
	topic: z.string().nullable().optional(),
	payload: z.unknown()
});

const ScenarioSummarySchema = z.object({
	name: z.string(),
	seed: z.number().nullable().optional(),
	timeline: z.array(ScenarioStepSummarySchema),
	assertionCount: z.number().int().nonnegative()
});

const ScenarioAssertionResultSchema = z.object({
	scenario: z.string(),
	index: z.number().int().nonnegative(),
	at: z.number(),
	passed: z.boolean(),
	failures: z.array(z.string()),
	tick: z.number().int().optional()
});

export const ScenarioStatusSchema = z.object({
	enabled: z.boolean(),
	active: z.string().nullable(),
	elapsed: z.number(),
	appliedSteps: z.number().int().nonnegative(),
	totalSteps: z.number().int().nonnegative(),
	assertionsComplete: z.boolean(),
	assertionsPassed: z.boolean(),
	assertions: z.array(ScenarioAssertionResultSchema),
	scenarioSeconds: z.number().optional(),
	assertionCount: z.number().int().nonnegative().optional(),
	timeline: z.array(ScenarioTimelineStepSchema).optional(),
	traces: z.record(z.string(), z.string()).optional(),
	faults: z.array(ScenarioFaultSchema).optional(),
	observations: z.array(ScenarioObservationSchema).optional()
});

export const ClockStatusSchema = z
	.object({
		mode: z.string(),
		tick: z.number().int().nonnegative(),
		tickInterval: z.number(),
		elapsed: z.number(),
		paused: z.boolean()
	})
	.passthrough();

export const ScenarioDocumentSchema = z.object({
	enabled: z.boolean(),
	active: z.string().nullable(),
	elapsed: z.number(),
	scenarios: z.array(ScenarioSummarySchema),
	status: ScenarioStatusSchema
});

export const AsyncApiDocumentSchema = z.object({
	channels: z.record(z.string(), z.unknown()).optional(),
	components: z
		.object({
			schemas: z.record(z.string(), z.unknown()).optional()
		})
		.optional(),
	'x-dkoi': z
		.object({
			devices: z
				.array(
					z.object({
						id: z.string().min(1),
						kind: z.string().nullable().optional(),
						site: z.string().nullable().optional(),
						area: z.string().nullable().optional(),
						line: z.string().nullable().optional(),
						tags: z.array(z.string()).optional(),
						telemetry: z.array(z.string()).optional(),
						controls: z.array(z.string()).optional(),
						alarms: z.array(z.string()).optional()
					})
				)
				.optional()
		})
		.optional()
});

export const TelemetryPayloadSchema = z.record(z.string(), z.unknown());

export const DkoiEventSchema = z.object({
	type: z.string().min(1),
	version: z.number().int().positive(),
	ts: z.string().min(1),
	deviceId: z.string().optional(),
	payload: z.record(z.string(), z.unknown())
});

export type ConsoleError = z.infer<typeof ConsoleErrorSchema>;
export type DkoiDevice = z.infer<typeof DkoiDeviceSchema>;
export type DkoiControl = z.infer<typeof DkoiControlSchema>;
export type Capabilities = z.infer<typeof CapabilitiesSchema>;
export type ProtocolMap = z.infer<typeof ProtocolMapSchema>;
export type ScenarioDocument = z.infer<typeof ScenarioDocumentSchema>;
export type ScenarioStatus = z.infer<typeof ScenarioStatusSchema>;
export type ClockStatus = z.infer<typeof ClockStatusSchema>;
export type AsyncApiDocument = z.infer<typeof AsyncApiDocumentSchema>;
export type DkoiEvent = z.infer<typeof DkoiEventSchema>;
export type JsonObject = z.infer<typeof JsonObjectSchema>;
