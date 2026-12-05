import type { Capabilities } from '#lib/dkoi/validators.js';

type CapabilityPath = `features.${string}` | `transports.${string}.enabled`;

export interface ConsoleFeature {
	label: string;
	requires: CapabilityPath[];
	route: string;
}

export const consoleFeatureMatrix = {
	devices: {
		label: 'Devices',
		requires: ['features.devices'],
		route: '/console/devices'
	},
	restInspector: {
		label: 'REST inspector',
		requires: ['transports.rest.enabled'],
		route: '/console/protocols/rest'
	},
	scenarios: {
		label: 'Scenarios',
		requires: ['features.scenarios'],
		route: '/console/scenarios'
	},
	schemaExplorer: {
		label: 'Schemas',
		requires: ['features.schemas'],
		route: '/console/schemas'
	},
	contractExplorer: {
		label: 'Contracts',
		requires: ['features.contracts'],
		route: '/console/settings/diagnostics'
	},
	mqttInspector: {
		label: 'MQTT inspector',
		requires: ['transports.mqtt.enabled'],
		route: '/console/protocols/mqtt'
	},
	websocketInspector: {
		label: 'WebSocket inspector',
		requires: ['transports.websocket.enabled'],
		route: '/console/protocols/websocket'
	},
	opcuaInspector: {
		label: 'OPC UA inspector',
		requires: ['transports.opcua.enabled'],
		route: '/console/protocols/opcua'
	},
	modbusInspector: {
		label: 'Modbus inspector',
		requires: ['transports.modbus.enabled'],
		route: '/console/protocols/modbus'
	},
	kafkaInspector: {
		label: 'Kafka inspector',
		requires: ['transports.kafka.enabled'],
		route: '/console/protocols/kafka'
	},
	fileOutput: {
		label: 'File output',
		requires: ['transports.file.enabled'],
		route: '/console/protocols/file'
	},
	webhooks: {
		label: 'Webhooks',
		requires: ['transports.webhook.enabled'],
		route: '/console/protocols/webhook'
	},
	metrics: {
		label: 'Metrics',
		requires: ['features.metrics'],
		route: '/metrics'
	}
} satisfies Record<string, ConsoleFeature>;

export type ConsoleFeatureKey = keyof typeof consoleFeatureMatrix;

export function isConsoleFeatureEnabled(feature: ConsoleFeature, capabilities: Capabilities) {
	return feature.requires.every((requirement) => resolveCapabilityPath(capabilities, requirement));
}

function resolveCapabilityPath(capabilities: Capabilities, requirement: CapabilityPath) {
	const parts = requirement.split('.');
	if (parts[0] === 'features') {
		return capabilities.features[parts[1]] === true;
	}

	const transportName = parts[1];
	return capabilities.transports[transportName]?.enabled === true;
}
