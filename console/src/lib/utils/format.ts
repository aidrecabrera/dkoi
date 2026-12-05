import type { FormatType } from '#lib/types/index.js';

export function encode(data: unknown, format: FormatType): string | ArrayBuffer {
	switch (format) {
		case 'json':
			return JSON.stringify(data);
		case 'cbor':
			throw new Error('CBOR encoding requires installing `cbor-x`');
		case 'msgpack':
			throw new Error('MsgPack encoding requires installing `@msgpack/msgpack`');
		case 'protobuf':
			throw new Error('Protobuf encoding requires a compiled schema');
	}
}

export function decode(buffer: string | Uint8Array, format: FormatType): unknown {
	switch (format) {
		case 'json': {
			const text = typeof buffer === 'string' ? buffer : new TextDecoder().decode(buffer);
			return JSON.parse(text);
		}
		case 'cbor':
			throw new Error('CBOR decoding requires installing `cbor-x`');
		case 'msgpack':
			throw new Error('MsgPack decoding requires installing `@msgpack/msgpack`');
		case 'protobuf':
			throw new Error('Protobuf decoding requires a compiled schema');
	}
}

export function getContentType(format: FormatType): string {
	switch (format) {
		case 'json':
			return 'application/json';
		case 'cbor':
			return 'application/cbor';
		case 'msgpack':
			return 'application/x-msgpack';
		case 'protobuf':
			return 'application/x-protobuf';
	}
}
