<script lang="ts">
	import SelectAtom from '../primitives/Select.svelte';

	interface Props {
		value?: string;
		onValueChange?: (value: string) => void;
	}

	let { value = $bindable('json'), onValueChange }: Props = $props();

	const items = [
		{ value: 'json', label: 'JSON' },
		{ value: 'cbor', label: 'CBOR' },
		{ value: 'msgpack', label: 'MsgPack' },
		{ value: 'protobuf', label: 'Protobuf' }
	];
</script>

<SelectAtom {items} bind:value {onValueChange} />
