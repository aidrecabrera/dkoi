import type { FormatType } from '#lib/types/index.js';

// an empty VITE_API_BASE_URL, as in the build that dkoi serves at /ui, calls the API on the same origin
export const API_CONFIG = {
	get baseUrl() {
		return import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000';
	},
	format: (import.meta.env.VITE_API_FORMAT ?? 'json') as FormatType,
	timeout: Number(import.meta.env.VITE_API_TIMEOUT ?? 5000)
};

export const DKOI_DEMO_MODE = import.meta.env.VITE_DKOI_DEMO_MODE === 'true';

export const WS_CONFIG = {
	get url() {
		if (import.meta.env.VITE_WS_URL) return import.meta.env.VITE_WS_URL;
		if (!API_CONFIG.baseUrl && typeof location !== 'undefined') {
			return `${location.protocol === 'https:' ? 'wss' : 'ws'}://${location.host}`;
		}
		return API_CONFIG.baseUrl.replace(/^http/, 'ws');
	},
	pingIntervalMs: 15_000,
	maxReconnectDelayMs: 30_000
};

export const STALE_THRESHOLD_MS = 5_000;
export const TIME_SERIES_WINDOW_MS = 60_000;
export const CHART_MAX_POINTS = 60;
export const CONTROL_TIMEOUT_MS = 10_000;
