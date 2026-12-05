import { z } from 'zod';

const baseControlSchema = z.object({
	key: z.string().min(1),
	label: z.string().min(1),
	writable: z.literal(true),
	unit: z.string().optional(),
	description: z.string().optional()
});

export const floatControlSchema = baseControlSchema.extend({
	type: z.literal('float'),
	min: z.number().optional(),
	max: z.number().optional(),
	step: z.number().positive().optional(),
	precision: z.number().int().nonnegative().optional()
});

export const integerControlSchema = baseControlSchema.extend({
	type: z.literal('integer'),
	min: z.number().int().optional(),
	max: z.number().int().optional(),
	step: z.number().int().positive().optional()
});

export const enumControlSchema = baseControlSchema.extend({
	type: z.literal('enum'),
	enumValues: z.array(z.string()).min(1)
});

export const booleanControlSchema = baseControlSchema.extend({
	type: z.literal('boolean')
});

export const controlFieldSchema = z.discriminatedUnion('type', [
	floatControlSchema,
	integerControlSchema,
	enumControlSchema,
	booleanControlSchema
]);

export const controlCommandSchema = z.object({
	deviceKey: z.string().min(1),
	controlKey: z.string().min(1),
	value: z.union([z.number(), z.string(), z.boolean(), z.null()]),
	timestamp: z.number().nonnegative(),
	commandId: z.string().uuid()
});

export const controlAckSchema = z.object({
	commandId: z.string().uuid(),
	status: z.enum(['accepted', 'rejected', 'timeout']),
	message: z.string().optional(),
	timestamp: z.number().nonnegative()
});
