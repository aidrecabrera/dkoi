import type { FormatType } from '#lib/types/index.js';
import { encode, decode } from '#lib/utils/format.js';
import { WS_CONFIG } from '#lib/config.js';

/* eslint svelte/prefer-svelte-reactivity: "off" */

type MessageHandler = (data: unknown) => void;

interface WsMessage {
	type: string;
	[key: string]: unknown;
}

export class ConnectionStore {
	#ws: WebSocket | null = null;
	#url = '';
	#reconnectAttempts = 0;
	#reconnectTimer: ReturnType<typeof setTimeout> | null = null;
	#pingTimer: ReturnType<typeof setInterval> | null = null;
	#pingSentAt = 0;
	#handlers = new Set<MessageHandler>();
	#format: FormatType = 'json';
	#intentionalClose = false;

	status = $state<'connecting' | 'connected' | 'reconnecting' | 'disconnected'>('disconnected');
	latencyMs = $state<number | null>(null);

	connect(url: string = WS_CONFIG.url, format: FormatType = 'json') {
		this.#url = url;
		this.#format = format;
		this.#intentionalClose = false;
		this.#open();
	}

	#open() {
		if (this.#ws?.readyState === WebSocket.OPEN || this.#ws?.readyState === WebSocket.CONNECTING) {
			return;
		}

		this.status = this.#reconnectAttempts > 0 ? 'reconnecting' : 'connecting';
		this.#ws = new WebSocket(this.#url);

		this.#ws.onopen = () => {
			this.status = 'connected';
			this.#reconnectAttempts = 0;
			this.#startPing();
		};

		this.#ws.onmessage = (event) => {
			try {
				const raw =
					typeof event.data === 'string' ? event.data : new Uint8Array(event.data as ArrayBuffer);
				const data = decode(raw, this.#format) as WsMessage;

				if (data.type === 'pong' || data.type === 'connection.pong') {
					if (this.#pingSentAt > 0) {
						this.latencyMs = Date.now() - this.#pingSentAt;
						this.#pingSentAt = 0;
					}
					return;
				}

				for (const handler of this.#handlers) {
					handler(data);
				}
			} catch {
				// Malformed message — swallow
			}
		};

		this.#ws.onclose = () => {
			this.#stopPing();
			if (!this.#intentionalClose) {
				this.#scheduleReconnect();
			} else {
				this.status = 'disconnected';
			}
		};

		this.#ws.onerror = () => {
			this.#ws?.close();
		};
	}

	#scheduleReconnect() {
		const base = Math.min(1000 * Math.pow(2, this.#reconnectAttempts), 30000);
		const delay = base * (0.75 + Math.random() * 0.5);
		this.#reconnectAttempts++;
		this.status = 'reconnecting';

		this.#reconnectTimer = setTimeout(() => {
			this.#open();
		}, delay);
	}

	#startPing() {
		this.#stopPing();
		this.#pingTimer = setInterval(() => {
			if (this.#ws?.readyState === WebSocket.OPEN) {
				this.#pingSentAt = Date.now();
				this.send({ type: 'ping' });
			}
		}, WS_CONFIG.pingIntervalMs);
	}

	#stopPing() {
		if (this.#pingTimer) {
			clearInterval(this.#pingTimer);
			this.#pingTimer = null;
		}
		this.#pingSentAt = 0;
	}

	send(data: unknown) {
		if (this.#ws?.readyState !== WebSocket.OPEN) return;
		const encoded = encode(data, this.#format);
		this.#ws.send(encoded as string | ArrayBuffer);
	}

	onMessage(handler: MessageHandler): () => void {
		this.#handlers.add(handler);
		return () => this.#handlers.delete(handler);
	}

	disconnect() {
		this.#intentionalClose = true;
		if (this.#reconnectTimer) {
			clearTimeout(this.#reconnectTimer);
			this.#reconnectTimer = null;
		}
		this.#stopPing();
		this.#ws?.close();
		this.#ws = null;
		this.status = 'disconnected';
		this.latencyMs = null;
	}
}

export const connection = new ConnectionStore();
