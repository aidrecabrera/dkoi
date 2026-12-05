import { z } from 'zod';

const baseFieldSchema = z.object({
	key: z.string().min(1),
	label: z.string().min(1),
	description: z.string().optional()
});

export const floatFieldSchema = baseFieldSchema.extend({
	type: z.literal('float'),
	unit: z.string().optional(),
	min: z.number().optional(),
	max: z.number().optional(),
	precision: z.number().int().nonnegative().optional()
});

export const integerFieldSchema = baseFieldSchema.extend({
	type: z.literal('integer'),
	unit: z.string().optional(),
	min: z.number().int().optional(),
	max: z.number().int().optional()
});

export const enumFieldSchema = baseFieldSchema.extend({
	type: z.literal('enum'),
	enumValues: z.array(z.string()).min(1)
});

export const booleanFieldSchema = baseFieldSchema.extend({
	type: z.literal('boolean')
});

export const stringFieldSchema = baseFieldSchema.extend({
	type: z.literal('string')
});

export const telemetryFieldSchema = z.discriminatedUnion('type', [
	floatFieldSchema,
	integerFieldSchema,
	enumFieldSchema,
	booleanFieldSchema,
	stringFieldSchema
]);

export const telemetryReadingSchema = z.object({
	deviceKey: z.string().min(1),
	fieldKey: z.string().min(1),
	value: z.union([z.number(), z.string(), z.boolean(), z.null()]),
	timestamp: z.number().nonnegative(),
	quality: z.enum(['good', 'uncertain', 'bad'])
});

export const telemetrySnapshotSchema = z.object({
	deviceId: z.string().min(1),
	readings: z.record(z.string(), telemetryReadingSchema),
	fetchedAt: z.number().nonnegative()
});

export const timeSeriesPointSchema = z.object({
	timestamp: z.number().nonnegative(),
	value: z.number()
});
