import type { TelemetryField, TelemetryValue } from '#lib/types/index.js';

export function formatValue(value: TelemetryValue, field: TelemetryField): string {
	if (value === null || value === undefined) return '—';

	if (field.type === 'enum' && field.enumValues) {
		return String(value);
	}

	if (field.type === 'boolean') {
		return value ? 'ON' : 'OFF';
	}

	if (typeof value === 'number') {
		const precision = field.precision ?? (field.type === 'integer' ? 0 : 2);
		const formatted = formatNumber(value, precision);
		return field.unit ? `${formatted} ${field.unit}` : formatted;
	}

	return String(value);
}

export function formatTimestamp(ts: number): string {
	const now = Date.now();
	const diff = now - ts;

	if (diff < 1000) return 'now';
	if (diff < 60_000) return `${Math.floor(diff / 1000)}s ago`;
	if (diff < 3_600_000) return `${Math.floor(diff / 60_000)}m ago`;
	if (diff < 86_400_000) return `${Math.floor(diff / 3_600_000)}h ago`;

	return new Intl.DateTimeFormat('en', {
		month: 'short',
		day: 'numeric',
		hour: '2-digit',
		minute: '2-digit'
	}).format(ts);
}

export function formatNumber(value: number, precision: number): string {
	return new Intl.NumberFormat('en', {
		minimumFractionDigits: precision,
		maximumFractionDigits: precision
	}).format(value);
}

export function formatPercent(value: number, min: number, max: number): string {
	const pct = Math.max(0, Math.min(100, ((value - min) / (max - min)) * 100));
	return `${formatNumber(pct, 1)}%`;
}

export function statusColor(status: 'online' | 'offline' | 'stale' | 'fault'): string {
	switch (status) {
		case 'online':
			return 'var(--color-success)';
		case 'offline':
			return 'var(--color-fg-disabled)';
		case 'stale':
			return 'var(--color-warning)';
		case 'fault':
			return 'var(--color-danger)';
	}
}

export function qualityColor(quality: 'good' | 'uncertain' | 'bad'): string {
	switch (quality) {
		case 'good':
			return 'var(--color-success)';
		case 'uncertain':
			return 'var(--color-warning)';
		case 'bad':
			return 'var(--color-danger)';
	}
}
