import type {
	DeviceId,
	TelemetryReading,
	TelemetrySnapshot,
	TimeSeriesPoint
} from '#lib/types/index.js';
import { telemetryReadingSchema } from '#lib/schemas/index.js';
import { STALE_THRESHOLD_MS, CHART_MAX_POINTS } from '#lib/config.js';

export class TelemetryStore {
	#deviceId: DeviceId;
	#maxPoints: number;
	#staleTimer: ReturnType<typeof setInterval> | null = null;

	readings = $state<Record<string, TelemetryReading>>({});
	timeSeries = $state<Record<string, TimeSeriesPoint[]>>({});
	lastMessageAt = $state<number>(0);
	error = $state<Error | null>(null);
	status = $state<'live' | 'stale' | 'disconnected' | 'error'>('disconnected');

	constructor(deviceId: DeviceId, maxPoints = CHART_MAX_POINTS) {
		this.#deviceId = deviceId;
		this.#maxPoints = maxPoints;
		this.#startStaleCheck();
	}

	#startStaleCheck() {
		this.#staleTimer = setInterval(() => {
			if (this.error) {
				this.status = 'error';
				return;
			}
			if (this.lastMessageAt === 0) {
				this.status = 'disconnected';
				return;
			}
			const age = Date.now() - this.lastMessageAt;
			this.status = age > STALE_THRESHOLD_MS ? 'stale' : 'live';
		}, 1000);
	}

	getReading(fieldKey: string): TelemetryReading | undefined {
		return this.readings[fieldKey];
	}

	getTimeSeries(fieldKey: string): TimeSeriesPoint[] {
		return this.timeSeries[fieldKey] ?? [];
	}

	getSnapshot(): TelemetrySnapshot {
		return {
			deviceId: this.#deviceId,
			readings: { ...this.readings },
			fetchedAt: Date.now()
		};
	}

	ingest(raw: unknown) {
		const parsed = telemetryReadingSchema.safeParse(raw);
		if (!parsed.success) {
			this.error = new Error(`Invalid reading: ${parsed.error.message}`);
			return;
		}

		const reading = parsed.data;
		this.readings = { ...this.readings, [reading.fieldKey]: reading };

		if (typeof reading.value === 'number') {
			const existing = this.timeSeries[reading.fieldKey] ?? [];
			const point: TimeSeriesPoint = { timestamp: reading.timestamp, value: reading.value };
			const updated = [...existing, point];
			if (updated.length > this.#maxPoints) {
				updated.splice(0, updated.length - this.#maxPoints);
			}
			this.timeSeries = { ...this.timeSeries, [reading.fieldKey]: updated };
		}

		this.lastMessageAt = Date.now();
		this.error = null;
	}

	loadSnapshot(snapshot: TelemetrySnapshot) {
		for (const reading of Object.values(snapshot.readings)) {
			this.ingest(reading);
		}
	}

	destroy() {
		if (this.#staleTimer) {
			clearInterval(this.#staleTimer);
			this.#staleTimer = null;
		}
		this.readings = {};
		this.timeSeries = {};
		this.status = 'disconnected';
	}
}
