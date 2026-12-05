export type DeviceId = string & { __brand: 'DeviceId' };

export function deviceId(id: string): DeviceId {
	return id as DeviceId;
}

export interface ConnectionInfo {
	protocol: 'mqtt' | 'coap' | 'http';
	endpoint: string;
	status: 'connected' | 'disconnected' | 'degraded';
	latencyMs: number | null;
}

export interface Device {
	id: DeviceId;
	name: string;
	type: string;
	online: boolean;
	lastSeen: Date;
	metadata: Record<string, unknown>;
	connection: ConnectionInfo;
}

export interface DeviceSummary {
	id: DeviceId;
	name: string;
	type: string;
	online: boolean;
	lastSeen: Date;
}

export interface DeviceAlert {
	deviceId: DeviceId;
	deviceName: string;
	fieldKey: string;
	fieldLabel: string;
	message: string;
	severity: 'warning' | 'critical';
	timestamp: number;
}

export interface SystemMetrics {
	totalDevices: number;
	onlineCount: number;
	offlineCount: number;
	alertCount: number;
	systemUptime: number;
	avgLatency: number | null;
}
