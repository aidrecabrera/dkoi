import { describe, expect, it } from 'vitest';
import { z } from 'zod';

import { requestJson } from './rest';

describe('dkoi REST client', () => {
	it('validates response payloads before returning data', async () => {
		const fetcher = async () =>
			new Response(JSON.stringify({ ok: true }), {
				status: 200,
				headers: { 'content-type': 'application/json' }
			});

		await expect(
			requestJson('/ok', z.object({ ok: z.literal(true) }), undefined, fetcher)
		).resolves.toEqual({
			ok: true
		});
		await expect(
			requestJson('/ok', z.object({ ok: z.literal(false) }), undefined, fetcher)
		).rejects.toMatchObject({
			code: 'dkoi.request_failed'
		});
	});
});
