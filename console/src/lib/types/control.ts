import type { TelemetryValue } from './telemetry';

export type ControlType = 'float' | 'integer' | 'enum' | 'boolean';

export interface ControlField {
	key: string;
	label: string;
	type: ControlType;
	unit?: string;
	min?: number;
	max?: number;
	step?: number;
	precision?: number;
	enumValues?: string[];
	writable: true;
}

export interface ControlCommand {
	deviceKey: string;
	controlKey: string;
	value: TelemetryValue;
	timestamp: number;
	commandId: string;
}

export interface ControlAck {
	commandId: string;
	status: 'accepted' | 'rejected' | 'timeout';
	message?: string;
	timestamp: number;
}

export type ControlPendingStatus = 'idle' | 'pending' | 'acknowledged' | 'rejected' | 'timeout';
