export type FormatType = 'json' | 'cbor' | 'msgpack' | 'protobuf';

export interface ApiConfig {
	baseUrl: string;
	format: FormatType;
	timeout: number;
}

export interface PaginatedResponse<T> {
	data: T[];
	total: number;
	offset: number;
	limit: number;
}

export interface ApiError {
	status: number;
	message: string;
	code: string;
}
