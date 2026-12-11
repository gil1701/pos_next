<template>
	<div
		v-if="isOffline"
		role="alert"
		aria-live="assertive"
		data-testid="offline-shift-warning"
		class="flex items-start gap-3 border-b border-amber-300 bg-amber-50 px-4 py-3 text-amber-950"
	>
		<svg
			class="mt-0.5 h-5 w-5 shrink-0 text-amber-700"
			fill="none"
			stroke="currentColor"
			viewBox="0 0 24 24"
			aria-hidden="true"
		>
			<path
				stroke-linecap="round"
				stroke-linejoin="round"
				stroke-width="2"
				d="M12 9v4m0 4h.01M10.29 3.86L1.82 18a2 2 0 001.71 3h16.94a2 2 0 001.71-3L13.71 3.86a2 2 0 00-3.42 0z"
			/>
		</svg>
		<div class="min-w-0">
			<p class="text-sm font-semibold">{{ __("Offline invoice shift warning") }}</p>
			<p class="mt-0.5 text-sm leading-5">
				{{
					__(
						"Without an internet connection, POS cannot verify that an open shift exists on the server. An offline invoice may not be registered when it synchronizes if the shift is not open.",
					)
				}}
			</p>
		</div>
	</div>
</template>

<script setup>
import { __ } from "@/utils/translation";

defineProps({
	isOffline: {
		type: Boolean,
		default: false,
	},
});
</script>