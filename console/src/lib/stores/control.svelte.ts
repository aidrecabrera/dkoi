import type {
	DeviceId,
	ControlAck,
	ControlCommand,
	ControlPendingStatus,
	TelemetryValue
} from '#lib/types/index.js';
import { controlCommandSchema, controlAckSchema } from '#lib/schemas/index.js';
import { CONTROL_TIMEOUT_MS } from '#lib/config.js';

/* eslint svelte/prefer-svelte-reactivity: "off" */

interface PendingEntry {
	resolve: (ack: ControlAck) => void;
	reject: (error: Error) => void;
	timer: ReturnType<typeof setTimeout>;
	controlKey: string;
}

type SendFn = (
	controlKey: string,
	value: TelemetryValue,
	command: ControlCommand
) => Promise<unknown> | unknown;

export class ControlStore {
	#deviceId: DeviceId;
	#send: SendFn;
	#pending = new Map<string, PendingEntry>();

	pendingStatus = $state<Record<string, ControlPendingStatus>>({});

	constructor(deviceId: DeviceId, send: SendFn) {
		this.#deviceId = deviceId;
		this.#send = send;
	}

	async sendCommand(controlKey: string, value: TelemetryValue): Promise<ControlAck> {
		const commandId = crypto.randomUUID();
		const command: ControlCommand = {
			deviceKey: this.#deviceId,
			controlKey,
			value,
			timestamp: Date.now(),
			commandId
		};

		const parsed = controlCommandSchema.safeParse(command);
		if (!parsed.success) {
			throw new Error(`Invalid command: ${parsed.error.message}`);
		}

		this.pendingStatus = { ...this.pendingStatus, [controlKey]: 'pending' };

		return new Promise<ControlAck>((resolve, reject) => {
			const timer = setTimeout(() => {
				this.#pending.delete(commandId);
				this.pendingStatus = { ...this.pendingStatus, [controlKey]: 'timeout' };
				reject(new Error(`Command timed out: ${controlKey}`));
			}, CONTROL_TIMEOUT_MS);

			this.#pending.set(commandId, { resolve, reject, timer, controlKey });
			Promise.resolve(this.#send(controlKey, value, command))
				.then((result) => {
					if (isRejectedResult(result)) {
						this.ingestAck({
							commandId,
							status: 'rejected',
							message: result.message,
							timestamp: Date.now()
						});
						return;
					}
					this.ingestAck({
						commandId,
						status: 'accepted',
						timestamp: Date.now()
					});
				})
				.catch((error: unknown) => {
					this.ingestAck({
						commandId,
						status: 'rejected',
						message: error instanceof Error ? error.message : String(error),
						timestamp: Date.now()
					});
				});
		});
	}

	ingestAck(raw: unknown) {
		const parsed = controlAckSchema.safeParse(raw);
		if (!parsed.success) return;

		const ack = parsed.data;
		const entry = this.#pending.get(ack.commandId);
		if (!entry) return;

		clearTimeout(entry.timer);
		this.#pending.delete(ack.commandId);

		const controlKey = entry.controlKey;
		this.pendingStatus = {
			...this.pendingStatus,
			[controlKey]: ack.status === 'accepted' ? 'acknowledged' : ack.status
		};

		entry.resolve(ack);
	}

	getPending(controlKey: string): ControlPendingStatus {
		return this.pendingStatus[controlKey] ?? 'idle';
	}

	clearStatus(controlKey: string) {
		const next = { ...this.pendingStatus };
		delete next[controlKey];
		this.pendingStatus = next;
	}

	destroy() {
		for (const entry of this.#pending.values()) {
			clearTimeout(entry.timer);
			entry.reject(new Error('Store destroyed'));
		}
		this.#pending.clear();
		this.pendingStatus = {};
	}
}

function isRejectedResult(result: unknown): result is { status: 'rejected'; message?: string } {
	return (
		typeof result === 'object' &&
		result !== null &&
		'status' in result &&
		result.status === 'rejected'
	);
}
