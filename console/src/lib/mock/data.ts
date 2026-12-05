import {
	deviceId,
	type Device,
	type DeviceAlert,
	type SystemMetrics,
	type TelemetryField,
	type TelemetryReading,
	type TimeSeriesPoint,
	type ControlField,
	type TelemetryValue
} from '#lib/types/index.js';

interface DeviceProfile {
	type: string;
	telemetry: TelemetryField[];
	controls: ControlField[];
}

const PROFILES: DeviceProfile[] = [
	{
		type: 'temperature',
		telemetry: [
			{
				key: 'temperature',
				label: 'Temperature',
				type: 'float',
				unit: '°C',
				min: -40,
				max: 150,
				precision: 1
			},
			{
				key: 'humidity',
				label: 'Humidity',
				type: 'float',
				unit: '%',
				min: 0,
				max: 100,
				precision: 1
			}
		],
		controls: []
	},
	{
		type: 'pressure',
		telemetry: [
			{
				key: 'pressure',
				label: 'Pressure',
				type: 'float',
				unit: 'kPa',
				min: 0,
				max: 1000,
				precision: 2
			},
			{
				key: 'temperature',
				label: 'Temperature',
				type: 'float',
				unit: '°C',
				min: -20,
				max: 80,
				precision: 1
			}
		],
		controls: []
	},
	{
		type: 'vibration',
		telemetry: [
			{
				key: 'vibration_x',
				label: 'Vibration X',
				type: 'float',
				unit: 'mm/s',
				min: -50,
				max: 50,
				precision: 3
			},
			{
				key: 'vibration_y',
				label: 'Vibration Y',
				type: 'float',
				unit: 'mm/s',
				min: -50,
				max: 50,
				precision: 3
			},
			{
				key: 'vibration_z',
				label: 'Vibration Z',
				type: 'float',
				unit: 'mm/s',
				min: -50,
				max: 50,
				precision: 3
			},
			{ key: 'status', label: 'Status', type: 'enum', enumValues: ['normal', 'warning', 'alarm'] }
		],
		controls: []
	},
	{
		type: 'flow',
		telemetry: [
			{
				key: 'flow_rate',
				label: 'Flow Rate',
				type: 'float',
				unit: 'L/min',
				min: 0,
				max: 500,
				precision: 2
			},
			{
				key: 'total_flow',
				label: 'Total Flow',
				type: 'float',
				unit: 'L',
				min: 0,
				max: 999999,
				precision: 1
			},
			{ key: 'status', label: 'Status', type: 'enum', enumValues: ['running', 'stopped', 'fault'] }
		],
		controls: [
			{
				key: 'setpoint',
				label: 'Flow Setpoint',
				type: 'float',
				unit: 'L/min',
				min: 0,
				max: 500,
				step: 1,
				precision: 1,
				writable: true
			}
		]
	},
	{
		type: 'motor',
		telemetry: [
			{ key: 'speed', label: 'Speed', type: 'float', unit: 'RPM', min: 0, max: 3000, precision: 0 },
			{ key: 'current', label: 'Current', type: 'float', unit: 'A', min: 0, max: 50, precision: 2 },
			{
				key: 'voltage',
				label: 'Voltage',
				type: 'float',
				unit: 'V',
				min: 0,
				max: 480,
				precision: 1
			},
			{ key: 'mode', label: 'Mode', type: 'enum', enumValues: ['idle', 'running', 'fault'] },
			{ key: 'enabled', label: 'Enabled', type: 'boolean' }
		],
		controls: [
			{
				key: 'speed_target',
				label: 'Speed Target',
				type: 'float',
				unit: 'RPM',
				min: 0,
				max: 3000,
				step: 10,
				precision: 0,
				writable: true
			},
			{ key: 'enabled', label: 'Enable', type: 'boolean', writable: true },
			{ key: 'mode', label: 'Mode', type: 'enum', enumValues: ['idle', 'running'], writable: true }
		]
	}
];

const DEVICE_NAMES: Record<string, string[]> = {
	temperature: [
		'Reactor Core Temp',
		'Coolant Inlet',
		'Coolant Outlet',
		'Ambient Sensor',
		'Exhaust Gas'
	],
	pressure: ['Primary Line', 'Secondary Line', 'Differential', 'Tank Pressure'],
	vibration: ['Compressor Bearing', 'Turbine Shaft', 'Pump Motor', 'Fan Assembly'],
	flow: ['Main Supply', 'Return Line', 'Injection Port', 'Coolant Loop'],
	motor: ['Main Drive Motor', 'Feed Pump', 'Coolant Pump', 'Exhaust Fan']
};

const deviceCache = new Map<string, Device>();

function pick<T>(arr: T[]): T {
	return arr[Math.floor(Math.random() * arr.length)];
}

function getProfile(type?: string): DeviceProfile {
	if (type) return PROFILES.find((p) => p.type === type) ?? PROFILES[0];
	return pick(PROFILES);
}

export function generateDevice(id?: string, type?: string): Device {
	const profile = getProfile(type);
	const names = DEVICE_NAMES[profile.type] ?? [`${profile.type}-${id ?? '1'}`];
	const name = pick(names);
	const online = Math.random() > 0.15;

	return {
		id: deviceId(id ?? crypto.randomUUID()),
		name,
		type: profile.type,
		online,
		lastSeen: new Date(Date.now() - (online ? Math.random() * 60_000 : Math.random() * 86400_000)),
		metadata: {
			firmware: `v${Math.floor(Math.random() * 3) + 1}.${Math.floor(Math.random() * 10)}`
		},
		connection: {
			protocol: pick(['mqtt', 'coap', 'http']),
			endpoint: `dkoi.local/${profile.type}`,
			status: online ? 'connected' : 'disconnected',
			latencyMs: online ? Math.floor(Math.random() * 120) + 5 : null
		}
	};
}

export function generateDevices(count: number): Device[] {
	deviceCache.clear();
	const usedNames = new Set<string>();
	const devices: Device[] = [];

	for (let i = 0; i < count; i++) {
		let device = generateDevice(`device-${i + 1}`);
		let attempts = 0;
		while (usedNames.has(device.name) && attempts < 10) {
			device = generateDevice(`device-${i + 1}`, device.type);
			attempts++;
		}
		usedNames.add(device.name);
		deviceCache.set(device.id, device);
		devices.push(device);
	}

	return devices;
}

export function generateReading(field: TelemetryField, deviceKey: string): TelemetryReading {
	let value: TelemetryValue;

	switch (field.type) {
		case 'float': {
			const min = field.min ?? 0;
			const max = field.max ?? 100;
			value =
				Math.round((min + Math.random() * (max - min)) * Math.pow(10, field.precision ?? 2)) /
				Math.pow(10, field.precision ?? 2);
			break;
		}
		case 'integer': {
			const min = field.min ?? 0;
			const max = field.max ?? 100;
			value = Math.floor(min + Math.random() * (max - min));
			break;
		}
		case 'enum':
			value = pick(field.enumValues ?? ['unknown']);
			break;
		case 'boolean':
			value = Math.random() > 0.3;
			break;
		default:
			value = 'ok';
	}

	return {
		deviceKey,
		fieldKey: field.key,
		value,
		timestamp: Date.now(),
		quality: Math.random() > 0.05 ? 'good' : Math.random() > 0.5 ? 'uncertain' : 'bad'
	};
}

export function generateTimeSeries(field: TelemetryField, points: number): TimeSeriesPoint[] {
	if (field.type !== 'float' && field.type !== 'integer') return [];

	const now = Date.now();
	const min = field.min ?? 0;
	const max = field.max ?? 100;
	const mid = (min + max) / 2;
	const deviation = (max - min) * 0.08;
	let value = mid;

	return Array.from({ length: points }, (_, i) => {
		value += (Math.random() - 0.5) * deviation;
		value += (mid - value) * 0.06;
		value = Math.max(min, Math.min(max, value));

		const precision = field.precision ?? (field.type === 'integer' ? 0 : 2);
		const factor = Math.pow(10, precision);

		return {
			timestamp: now - (points - i) * 1000,
			value: Math.round(value * factor) / factor
		};
	});
}

export function getDeviceProfile(type: string): DeviceProfile | undefined {
	return PROFILES.find((p) => p.type === type);
}

export function getDeviceProfiles(): DeviceProfile[] {
	return PROFILES;
}

export function getCachedDevice(id: string): Device | undefined {
	return deviceCache.get(id);
}

export function generateAlerts(devices: Device[]): DeviceAlert[] {
	const alerts: DeviceAlert[] = [];

	for (const device of devices) {
		if (!device.online) {
			alerts.push({
				deviceId: device.id,
				deviceName: device.name,
				fieldKey: 'connection',
				fieldLabel: 'Connection',
				message: 'Device is offline',
				severity: 'warning',
				timestamp: Date.now() - Math.random() * 3600000
			});
		}
	}

	const onlineDevices = devices.filter((d) => d.online);
	const alertCount = Math.min(2, Math.floor(Math.random() * 3));
	const alertable = [...onlineDevices].sort(() => Math.random() - 0.5).slice(0, alertCount);

	for (const device of alertable) {
		const profile = getDeviceProfile(device.type);
		const numericField = profile?.telemetry.find((f) => f.type === 'float' || f.type === 'integer');
		if (numericField) {
			const isCritical = Math.random() > 0.6;
			alerts.push({
				deviceId: device.id,
				deviceName: device.name,
				fieldKey: numericField.key,
				fieldLabel: numericField.label,
				message: isCritical
					? `${numericField.label} critical level`
					: `${numericField.label} warning threshold`,
				severity: isCritical ? 'critical' : 'warning',
				timestamp: Date.now() - Math.random() * 1800000
			});
		}
	}

	return alerts.sort((a, b) => {
		if (a.severity === 'critical' && b.severity !== 'critical') return -1;
		if (b.severity === 'critical' && a.severity !== 'critical') return 1;
		return b.timestamp - a.timestamp;
	});
}

export function generateSystemMetrics(devices: Device[], alertCount: number): SystemMetrics {
	const onlineCount = devices.filter((d) => d.online).length;
	const offlineCount = devices.length - onlineCount;
	const latencies = devices
		.filter((d) => d.online && d.connection.latencyMs !== null)
		.map((d) => d.connection.latencyMs!);
	const avgLatency =
		latencies.length > 0
			? Math.round(latencies.reduce((a, b) => a + b, 0) / latencies.length)
			: null;

	return {
		totalDevices: devices.length,
		onlineCount,
		offlineCount,
		alertCount,
		systemUptime: devices.length > 0 ? (onlineCount / devices.length) * 100 : 0,
		avgLatency
	};
}
