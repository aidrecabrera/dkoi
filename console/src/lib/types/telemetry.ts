import type { DeviceId } from './device';

export type TelemetryValue = number | string | boolean | null;

export type TelemetryFieldType = 'float' | 'integer' | 'enum' | 'boolean' | 'string';

export interface TelemetryField {
	key: string;
	label: string;
	type: TelemetryFieldType;
	unit?: string;
	min?: number;
	max?: number;
	precision?: number;
	enumValues?: string[];
	description?: string;
}

export interface TelemetryReading {
	deviceKey: string;
	fieldKey: string;
	value: TelemetryValue;
	timestamp: number;
	quality: 'good' | 'uncertain' | 'bad';
}

export interface TelemetrySnapshot {
	deviceId: DeviceId;
	readings: Record<string, TelemetryReading>;
	fetchedAt: number;
}

export interface TimeSeriesPoint {
	timestamp: number;
	value: number;
}

export interface TimeSeriesData {
	fieldKey: string;
	points: TimeSeriesPoint[];
	min: number;
	max: number;
	avg: number;
}
