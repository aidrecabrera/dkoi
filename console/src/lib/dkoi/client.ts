import { API_CONFIG, DKOI_DEMO_MODE } from '#lib/config.js';
import { deviceId, type Device, type DeviceAlert, type SystemMetrics } from '#lib/types/device.js';
import type { ControlField, ControlType } from '#lib/types/control.js';
import type { TelemetryField, TelemetryFieldType, TelemetryReading } from '#lib/types/telemetry.js';
import * as demo from '#lib/mock/dkoi.js';
import {
	advanceClock,
	getClock,
	getScenarioStatus,
	pauseClock,
	resumeClock,
	startFault,
	getCapabilities,
	getAsyncApi,
	getControls,
	getDevice,
	getOpenApi,
	getProtocols,
	getScenarios,
	listDevices,
	resetScenario,
	sendControl as postControl,
	startScenario
} from './rest';
import type { AsyncApiDocument, DkoiControl, DkoiDevice } from './validators';

export interface ConsoleDeviceData {
	device: Device;
	telemetryFields: TelemetryField[];
	controlFields: ControlField[];
	readings: Record<string, TelemetryReading>;
	alerts: DeviceAlert[];
}

export interface ProtocolTraceEntry {
	protocol: string;
	detail: string;
}

export const dkoi = {
	capabilities: {
		get: DKOI_DEMO_MODE ? demo.getCapabilities : getCapabilities
	},
	devices: {
		list: DKOI_DEMO_MODE ? demo.listDevices : listDevices,
		get: DKOI_DEMO_MODE ? demo.getDevice : getDevice,
		controls: DKOI_DEMO_MODE ? demo.getControls : getControls,
		sendControl: DKOI_DEMO_MODE ? demo.sendControl : postControl
	},
	contracts: {
		openapi: DKOI_DEMO_MODE ? demo.getOpenApi : getOpenApi,
		asyncapi: DKOI_DEMO_MODE ? demo.getAsyncApi : getAsyncApi
	},
	protocols: {
		status: DKOI_DEMO_MODE ? demo.getProtocols : getProtocols
	},
	scenarios: {
		list: DKOI_DEMO_MODE ? demo.getScenarios : getScenarios,
		start: DKOI_DEMO_MODE ? demo.startScenario : startScenario,
		reset: DKOI_DEMO_MODE ? demo.resetScenario : resetScenario,
		status: DKOI_DEMO_MODE ? demo.getScenarioStatus : getScenarioStatus
	},
	clock: {
		get: DKOI_DEMO_MODE ? demo.getClock : getClock,
		advance: DKOI_DEMO_MODE ? demo.advanceClock : advanceClock,
		pause: DKOI_DEMO_MODE ? demo.pauseClock : pauseClock,
		resume: DKOI_DEMO_MODE ? demo.resumeClock : resumeClock
	},
	faults: {
		start: DKOI_DEMO_MODE ? demo.startFault : startFault
	}
};

export async function fetchConsoleDashboard(fetcher?: typeof fetch) {
	const [ids, contract, capabilities, protocols, scenarios] = await Promise.all([
		dkoi.devices.list(fetcher),
		fetchContract(fetcher),
		dkoi.capabilities.get(fetcher),
		dkoi.protocols.status(fetcher),
		dkoi.scenarios.list(fetcher)
	]);
	const devicesData = await Promise.all(ids.map((id) => fetchConsoleDevice(id, contract, fetcher)));
	const devices = devicesData.map((item) => item.device);
	const alerts = devicesData.flatMap((item) => item.alerts);
	const primaryReadings = Object.fromEntries(
		devicesData.map((item) => [item.device.id, primaryReading(item.telemetryFields, item.readings)])
	);

	return {
		devices,
		alerts,
		metrics: systemMetrics(devices, alerts),
		primaryReadings,
		protocolTrace: protocolTrace(contract, capabilities, protocols, devices.length),
		scenarios,
		capabilities
	};
}

export async function fetchConsoleDevice(
	id: string,
	contract?: AsyncApiDocument | null,
	fetcher?: typeof fetch
): Promise<ConsoleDeviceData> {
	contract ??= await fetchContract(fetcher);
	const [rawDevice, rawControls] = await Promise.all([
		dkoi.devices.get(id, fetcher),
		dkoi.devices.controls(id, fetcher)
	]);
	const telemetry = rawDevice.telemetry ?? {};
	const summary = contract?.['x-dkoi']?.devices?.find((item) => item.id === id);
	const metadata = {
		...(rawDevice.metadata ?? {}),
		...(summary?.site ? { site: summary.site } : {}),
		...(summary?.area ? { area: summary.area } : {}),
		...(summary?.line ? { line: summary.line } : {}),
		...(summary?.tags?.length ? { tags: summary.tags } : {})
	};
	const telemetryFields = telemetryFieldsFor(id, telemetry, contract);
	const controlFields = Object.entries(rawControls).map(([key, control]) =>
		controlFieldFor(key, control, telemetryFields)
	);
	const readings = telemetryPayloadToReadings(id, telemetry);
	const alerts = alertsFor(rawDevice, telemetryFields);

	return {
		device: {
			id: deviceId(rawDevice.id),
			name: humanize(rawDevice.id),
			type: summary?.kind ?? String(rawDevice.metadata?.kind ?? 'dkoi'),
			online: true,
			lastSeen: new Date(),
			metadata,
			connection: {
				protocol: 'http',
				endpoint: `${API_CONFIG.baseUrl}/devices/${rawDevice.id}`,
				status: alerts.some((alert) => alert.severity === 'critical') ? 'degraded' : 'connected',
				latencyMs: null
			}
		},
		telemetryFields,
		controlFields,
		readings,
		alerts
	};
}

export function telemetryPayloadToReadings(deviceKey: string, payload: Record<string, unknown>) {
	const timestamp = normalizeTimestamp(payload.ts);
	return Object.fromEntries(
		Object.entries(payload)
			.filter(([key]) => key !== 'ts')
			.map(([fieldKey, value]) => [
				fieldKey,
				{
					deviceKey,
					fieldKey,
					value: normalizeValue(value),
					timestamp,
					quality: 'good' as const
				}
			])
	);
}

async function fetchContract(fetcher?: typeof fetch): Promise<AsyncApiDocument | null> {
	try {
		return await dkoi.contracts.asyncapi(fetcher);
	} catch {
		return null;
	}
}

function telemetryFieldsFor(
	id: string,
	telemetry: Record<string, unknown>,
	contract: AsyncApiDocument | null
): TelemetryField[] {
	const schema = findTelemetrySchema(id, contract);
	return Object.entries(telemetry).map(([key, value]) => {
		const property = schema?.[key] as Record<string, unknown> | undefined;
		const type = telemetryType(String(property?.type ?? typeof value));
		const field: TelemetryField = {
			key,
			label: humanize(key),
			type,
			unit: typeof property?.['x-unit'] === 'string' ? property['x-unit'] : undefined,
			min: numberMetadata(property, 'minimum') ?? numberMetadata(property, 'min'),
			max: numberMetadata(property, 'maximum') ?? numberMetadata(property, 'max'),
			precision: type === 'integer' ? 0 : typeof value === 'number' ? 2 : undefined
		};
		if (Array.isArray(property?.enum)) {
			field.enumValues = property.enum.map(String);
		}
		return field;
	});
}

function findTelemetrySchema(id: string, contract: AsyncApiDocument | null) {
	const schemas = contract?.components?.schemas ?? {};
	const suffix = 'TelemetryPayload';
	const named = Object.entries(schemas).find(
		([name]) => name.toLowerCase() === `${componentName(id)}${suffix}`.toLowerCase()
	)?.[1] as { properties?: Record<string, unknown> } | undefined;
	return named?.properties;
}

function controlFieldFor(
	key: string,
	control: DkoiControl,
	telemetryFields: TelemetryField[]
): ControlField {
	const type = controlType(control.type, control.allowed);
	const targetFieldName = control.targets?.split('.', 1)[0];
	const targetField = telemetryFields.find((field) => field.key === targetFieldName);
	const base = {
		key,
		label: humanize(key),
		type,
		writable: true as const,
		unit: targetField?.unit,
		min: control.min ?? targetField?.min,
		max: control.max ?? targetField?.max,
		precision: targetField?.precision
	};
	if (type === 'enum') {
		return { ...base, type, enumValues: control.allowed ?? ['ON', 'OFF'] };
	}
	if (type === 'boolean') {
		return { ...base, type };
	}
	return { ...base, type, step: type === 'integer' ? 1 : 0.1 };
}

function alertsFor(device: DkoiDevice, fields: TelemetryField[]) {
	const labels = new Map(fields.map((field) => [field.key, field.label]));
	return Object.entries(device.alarms ?? {})
		.filter(([, alarm]) => alarm.active)
		.map(([name, alarm]) => {
			const fieldKey = fieldFromCondition(alarm.condition) ?? name;
			return {
				deviceId: deviceId(device.id),
				deviceName: humanize(device.id),
				fieldKey,
				fieldLabel: labels.get(fieldKey) ?? humanize(fieldKey),
				message: `${humanize(name)}: ${alarm.condition ?? 'active'}`,
				severity: alarm.severity === 'critical' ? ('critical' as const) : ('warning' as const),
				timestamp: Date.now()
			};
		});
}

function primaryReading(fields: TelemetryField[], readings: Record<string, TelemetryReading>) {
	const field = fields.find((item) => item.type === 'float' || item.type === 'integer');
	const reading = field ? readings[field.key] : undefined;
	if (!field || typeof reading?.value !== 'number') return null;
	return {
		value: reading.value,
		unit: field.unit ?? '',
		label: field.label,
		precision: field.precision ?? 0
	};
}

function systemMetrics(devices: Device[], alerts: DeviceAlert[]): SystemMetrics {
	const onlineCount = devices.filter((device) => device.online).length;
	return {
		totalDevices: devices.length,
		onlineCount,
		offlineCount: devices.length - onlineCount,
		alertCount: alerts.length,
		systemUptime: devices.length === 0 ? 0 : (onlineCount / devices.length) * 100,
		avgLatency: null
	};
}

function protocolTrace(
	contract: AsyncApiDocument | null,
	capabilities: Awaited<ReturnType<typeof getCapabilities>>,
	protocols: Awaited<ReturnType<typeof getProtocols>>,
	deviceCount: number
) {
	const channels = Object.keys(contract?.channels ?? {}).filter((channel) => {
		if (channel.includes('/stream')) return capabilities.transports.websocket?.enabled;
		if (channel.startsWith(`${capabilities.transports.mqtt?.topicPrefix ?? 'dkoi'}/`)) {
			return capabilities.transports.mqtt?.enabled;
		}
		return true;
	});
	return [
		{ protocol: 'REST', detail: `/devices exposes ${deviceCount} live device records` },
		...protocols.devices.slice(0, 8).map((device) => ({
			protocol: 'REST',
			detail: `${device.deviceId}: ${device.rest.telemetryUrl}`
		})),
		...Object.entries(capabilities.transports)
			.filter(([, transport]) => transport.enabled === false)
			.map(([name]) => ({
				protocol: name.toUpperCase(),
				detail: 'Unavailable in this backend run'
			})),
		...channels.map((channel) => ({
			protocol: channel.includes('/stream')
				? 'WebSocket'
				: channel.includes('controls')
					? 'MQTT control'
					: 'MQTT',
			detail: channel
		}))
	];
}

function telemetryType(type: string): TelemetryFieldType {
	const normalized = type.toLowerCase();
	if (normalized === 'number' || normalized === 'float' || normalized === 'double') return 'float';
	if (normalized === 'integer' || normalized === 'int') return 'integer';
	if (normalized === 'boolean' || normalized === 'bool') return 'boolean';
	return 'string';
}

function controlType(type: string | undefined, allowed?: string[] | null): ControlType {
	const normalized = type?.toLowerCase();
	if (allowed?.length) {
		return allowed.every((item) => ['true', 'false'].includes(item.toLowerCase()))
			? 'boolean'
			: 'enum';
	}
	if (normalized === 'integer' || normalized === 'int') return 'integer';
	if (normalized === 'boolean' || normalized === 'bool') return 'boolean';
	if (normalized === 'enum') return 'enum';
	return 'float';
}

function normalizeTimestamp(value: unknown) {
	if (typeof value !== 'number') return Date.now();
	return value < 10_000_000_000 ? value * 1000 : value;
}

function normalizeValue(value: unknown) {
	if (
		typeof value === 'number' ||
		typeof value === 'string' ||
		typeof value === 'boolean' ||
		value === null
	) {
		return value;
	}
	return JSON.stringify(value);
}

function numberMetadata(property: Record<string, unknown> | undefined, key: string) {
	const value = property?.[key];
	return typeof value === 'number' ? value : undefined;
}

function fieldFromCondition(condition?: string) {
	return condition?.match(/^\s*([A-Za-z_]\w*)/)?.[1] ?? null;
}

function componentName(raw: string) {
	return raw
		.replace(/-/g, '_')
		.split('_')
		.filter(Boolean)
		.map((part) => part.charAt(0).toUpperCase() + part.slice(1))
		.join('');
}

function humanize(raw: string) {
	return raw.replace(/[_-]+/g, ' ').replace(/\b\w/g, (letter) => letter.toUpperCase());
}
