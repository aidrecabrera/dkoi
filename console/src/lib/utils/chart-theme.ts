import type { TelemetryField, TimeSeriesPoint } from '#lib/types/index.js';
import type { ChartConfiguration, ChartOptions } from 'chart.js';

function cssVar(name: string): string {
	if (typeof document === 'undefined') return '';
	return getComputedStyle(document.documentElement).getPropertyValue(name).trim();
}

export function getChartDefaults(): Record<string, unknown> {
	const fg = cssVar('--color-fg-muted');
	const border = cssVar('--color-border-subtle');

	return {
		color: fg,
		borderColor: border,
		font: { family: cssVar('--font-sans') || 'system-ui', size: 10, weight: 300 },
		animation: { duration: 300 }
	};
}

export function createTimeSeriesConfig(
	field: TelemetryField,
	points: TimeSeriesPoint[]
): ChartConfiguration<'line'> {
	const accent = cssVar('--color-accent');
	const accentMuted = cssVar('--color-accent-muted');
	const gridColor = cssVar('--color-border-subtle');
	const tickColor = cssVar('--color-fg-muted');

	return {
		type: 'line',
		data: {
			labels: points.map((p) => {
				const d = new Date(p.timestamp);
				return `${d.getHours().toString().padStart(2, '0')}:${d.getMinutes().toString().padStart(2, '0')}:${d.getSeconds().toString().padStart(2, '0')}`;
			}),
			datasets: [
				{
					data: points.map((p) => p.value),
					borderColor: accent,
					backgroundColor: accentMuted,
					borderWidth: 1.5,
					fill: true,
					pointRadius: 0,
					pointHitRadius: 8,
					tension: 0.35
				}
			]
		},
		options: {
			responsive: true,
			maintainAspectRatio: false,
			plugins: {
				legend: { display: false },
				tooltip: {
					enabled: true,
					backgroundColor: cssVar('--color-brand-dark') || '#142824',
					titleFont: { family: cssVar('--font-sans') || 'system-ui', size: 11, weight: 400 },
					bodyFont: {
						family: cssVar('--font-mono') || 'monospace',
						size: 12,
						weight: 500
					},
					padding: { x: 10, y: 8 },
					cornerRadius: 4,
					borderColor: 'rgba(255,255,255,0.1)',
					borderWidth: 1,
					displayColors: false
				}
			},
			scales: {
				x: {
					display: true,
					grid: { display: false },
					ticks: {
						maxTicksLimit: 6,
						font: { size: 10, weight: 300, family: cssVar('--font-sans') || 'system-ui' },
						color: tickColor
					},
					border: { display: false }
				},
				y: {
					display: true,
					grid: { color: gridColor, lineWidth: 0.5 },
					ticks: {
						font: { size: 10, weight: 300, family: cssVar('--font-sans') || 'system-ui' },
						color: tickColor,
						maxTicksLimit: 5
					},
					min: field.min,
					max: field.max,
					border: { display: false }
				}
			},
			interaction: { intersect: false, mode: 'index' }
		} satisfies ChartOptions<'line'>
	};
}

export function createGaugeConfig(
	field: TelemetryField,
	value: number
): ChartConfiguration<'doughnut'> {
	const min = field.min ?? 0;
	const max = field.max ?? 100;
	const pct = Math.max(0, Math.min(1, (value - min) / (max - min)));
	const accent = cssVar('--color-accent');
	const bg = cssVar('--color-bg-input');

	return {
		type: 'doughnut',
		data: {
			datasets: [
				{
					data: [pct, 1 - pct],
					backgroundColor: [accent, bg],
					borderWidth: 0,
					circumference: 270,
					rotation: 225
				}
			]
		},
		options: {
			responsive: true,
			maintainAspectRatio: false,
			cutout: '80%',
			plugins: { legend: { display: false }, tooltip: { enabled: false } }
		}
	};
}
