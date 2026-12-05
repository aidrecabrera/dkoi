import type { DkoiEvent } from '#lib/dkoi/validators.js';

const MAX_EVENTS = 500;

class EventStreamStore {
	events = $state<DkoiEvent[]>([]);
	unknownEvents = $state<DkoiEvent[]>([]);
	lastMessageAt = $state<number | null>(null);

	add(event: DkoiEvent) {
		this.lastMessageAt = Date.now();
		this.events = [event, ...this.events].slice(0, MAX_EVENTS);

		if (!knownEventTypes.has(event.type)) {
			this.unknownEvents = [event, ...this.unknownEvents].slice(0, MAX_EVENTS);
		}
	}

	clear() {
		this.events = [];
		this.unknownEvents = [];
		this.lastMessageAt = null;
	}
}

const knownEventTypes = new Set(['connection.pong', 'device.telemetry.updated', 'scenario.status']);

export const eventStream = new EventStreamStore();
