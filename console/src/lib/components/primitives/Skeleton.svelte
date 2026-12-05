<script lang="ts">
	interface Props {
		class?: string;
		width?: string;
		height?: string;
	}

	let { class: className = '', width, height }: Props = $props();
</script>

<div
	class="animate-pulse rounded-sm bg-bg-hover {className}"
	style="{width ? `width: ${width};` : ''} {height ? `height: ${height};` : ''}"
	aria-hidden="true"
></div>
