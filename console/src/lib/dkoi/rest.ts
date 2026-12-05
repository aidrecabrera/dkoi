import { API_CONFIG } from '#lib/config.js';
import {
	AsyncApiDocumentSchema,
	CapabilitiesSchema,
	ClockStatusSchema,
	DkoiControlMapSchema,
	DkoiControlResultSchema,
	DkoiDeviceListSchema,
	DkoiDeviceSchema,
	JsonObjectSchema,
	ProtocolMapSchema,
	ScenarioDocumentSchema,
	ScenarioStatusSchema,
	type AsyncApiDocument,
	type Capabilities,
	type ClockStatus,
	type ConsoleError,
	type DkoiControl,
	type DkoiDevice,
	type JsonObject,
	type ProtocolMap,
	type ScenarioDocument,
	type ScenarioStatus
} from './validators';

import type { z } from 'zod';

export async function requestJson<T>(
	path: string,
	schema: z.ZodType<T>,
	init?: RequestInit,
	fetcher: typeof fetch = fetch
): Promise<T> {
	const controller = new AbortController();
	const timeout = setTimeout(() => controller.abort(), API_CONFIG.timeout);
	try {
		const response = await fetcher(`${API_CONFIG.baseUrl}${path}`, {
			...init,
			signal: controller.signal
		});
		if (!response.ok) {
			throw toConsoleError(`${response.status}`, `${response.status} ${response.statusText}`, {
				path
			});
		}
		const raw: unknown = await response.json();
		return schema.parse(raw);
	} catch (error) {
		if (isConsoleError(error)) throw error;
		throw toConsoleError(
			'dkoi.request_failed',
			`Cannot connect to dkoi at ${API_CONFIG.baseUrl}.`,
			{
				path,
				error
			}
		);
	} finally {
		clearTimeout(timeout);
	}
}

export async function listDevices(fetcher?: typeof fetch): Promise<string[]> {
	return requestJson('/devices', DkoiDeviceListSchema, undefined, fetcher);
}

export async function getCapabilities(fetcher?: typeof fetch): Promise<Capabilities> {
	return requestJson('/capabilities', CapabilitiesSchema, undefined, fetcher);
}

export async function getDevice(id: string, fetcher?: typeof fetch): Promise<DkoiDevice> {
	return requestJson(`/devices/${encodeURIComponent(id)}`, DkoiDeviceSchema, undefined, fetcher);
}

export async function getControls(
	id: string,
	fetcher?: typeof fetch
): Promise<Record<string, DkoiControl>> {
	return requestJson(
		`/devices/${encodeURIComponent(id)}/controls`,
		DkoiControlMapSchema,
		undefined,
		fetcher
	);
}

export async function getAsyncApi(fetcher?: typeof fetch): Promise<AsyncApiDocument> {
	return requestJson('/asyncapi.json', AsyncApiDocumentSchema, undefined, fetcher);
}

export async function getOpenApi(fetcher?: typeof fetch): Promise<JsonObject> {
	return requestJson('/openapi.json', JsonObjectSchema, undefined, fetcher);
}

export async function getProtocols(fetcher?: typeof fetch): Promise<ProtocolMap> {
	return requestJson('/protocols', ProtocolMapSchema, undefined, fetcher);
}

export async function getScenarios(fetcher?: typeof fetch): Promise<ScenarioDocument> {
	return requestJson('/scenarios', ScenarioDocumentSchema, undefined, fetcher);
}

export async function startScenario(name: string): Promise<ScenarioStatus> {
	return requestJson(`/scenarios/${encodeURIComponent(name)}/start`, ScenarioStatusSchema, {
		method: 'POST'
	});
}

export async function resetScenario(): Promise<ScenarioStatus> {
	return requestJson('/scenarios/reset', ScenarioStatusSchema, {
		method: 'POST'
	});
}

export async function getScenarioStatus(fetcher?: typeof fetch): Promise<ScenarioStatus> {
	return requestJson('/scenarios/status', ScenarioStatusSchema, undefined, fetcher);
}

export async function getClock(fetcher?: typeof fetch): Promise<ClockStatus> {
	return requestJson('/clock', ClockStatusSchema, undefined, fetcher);
}

export async function advanceClock(duration: string): Promise<ClockStatus> {
	return requestJson('/clock/advance', ClockStatusSchema, {
		method: 'POST',
		headers: { 'content-type': 'application/json' },
		body: JSON.stringify({ duration })
	});
}

export async function pauseClock(): Promise<ClockStatus> {
	return requestJson('/clock/pause', ClockStatusSchema, { method: 'POST' });
}

export async function resumeClock(): Promise<ClockStatus> {
	return requestJson('/clock/resume', ClockStatusSchema, { method: 'POST' });
}

export interface FaultRequest {
	device: string;
	kind: string;
	field?: string;
	duration: string;
}

export async function startFault(fault: FaultRequest): Promise<ScenarioStatus> {
	return requestJson('/faults', ScenarioStatusSchema, {
		method: 'POST',
		headers: { 'content-type': 'application/json' },
		body: JSON.stringify(fault)
	});
}

export async function sendControl(deviceId: string, controlKey: string, value: unknown) {
	return requestJson(
		`/devices/${encodeURIComponent(deviceId)}/controls/${encodeURIComponent(controlKey)}`,
		DkoiControlResultSchema,
		{
			method: 'POST',
			headers: { 'content-type': 'application/json' },
			body: JSON.stringify({ value })
		}
	);
}

function toConsoleError(code: string, message: string, detail?: unknown): ConsoleError {
	return { code, message, detail };
}

function isConsoleError(error: unknown): error is ConsoleError {
	return (
		typeof error === 'object' &&
		error !== null &&
		'code' in error &&
		'message' in error &&
		typeof error.code === 'string' &&
		typeof error.message === 'string'
	);
}
