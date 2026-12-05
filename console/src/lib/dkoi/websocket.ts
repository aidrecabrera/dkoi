import { API_CONFIG, WS_CONFIG } from '#lib/config.js';
import { DkoiEventSchema, TelemetryPayloadSchema } from './validators';
import type { DkoiEvent } from './validators';

export function eventStreamUrl() {
	const base = WS_CONFIG.url.replace(/\/$/, '');
	return `${base}/events`;
}

export function deviceStreamUrl(id: string) {
	const base = WS_CONFIG.url.replace(/\/$/, '');
	return `${base}/devices/${encodeURIComponent(id)}/stream?format=${encodeURIComponent(API_CONFIG.format)}`;
}

export function parseTelemetryPayload(raw: string): Record<string, unknown> {
	const parsed: unknown = JSON.parse(raw);
	return TelemetryPayloadSchema.parse(parsed);
}

export function parseEventMessage(raw: unknown): DkoiEvent {
	const parsed: unknown = typeof raw === 'string' ? JSON.parse(raw) : raw;
	return DkoiEventSchema.parse(parsed);
}
