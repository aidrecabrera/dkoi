<script lang="ts">
	import { Switch } from 'bits-ui';

	interface Props {
		checked?: boolean;
		disabled?: boolean;
		onCheckedChange?: (checked: boolean) => void;
		label?: string;
	}

	let { checked = $bindable(false), disabled = false, onCheckedChange, label }: Props = $props();
</script>

<Switch.Root
	bind:checked
	{disabled}
	{onCheckedChange}
	aria-label={label}
	class="peer duration-normal inline-flex h-[20px] w-[36px] shrink-0 cursor-pointer items-center rounded-full border border-transparent transition-colors ease-default focus-visible:ring-2 focus-visible:ring-accent focus-visible:ring-offset-2 focus-visible:ring-offset-bg-app focus-visible:outline-none disabled:cursor-not-allowed disabled:opacity-50 data-[state=checked]:bg-accent data-[state=unchecked]:border-border-strong data-[state=unchecked]:bg-bg-input"
>
	<Switch.Thumb
		class="duration-normal pointer-events-none block h-4 w-4 rounded-full shadow-sm transition-transform ease-default data-[state=checked]:translate-x-4 data-[state=checked]:bg-bg-app data-[state=unchecked]:translate-x-0.5 data-[state=unchecked]:bg-bg-elevated"
	/>
</Switch.Root>
