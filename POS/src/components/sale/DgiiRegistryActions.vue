<template>
	<div class="mt-2">
		<label class="block text-[11px] font-medium text-indigo-800 mb-1">
			{{ __("Customer RNC/Cédula") }}
			<span v-if="requiresTaxpayer" aria-hidden="true">*</span>
		</label>
		<input
			data-testid="dgii-tax-id-input"
			:value="taxId"
			@input="onTaxIdInput"
			inputmode="numeric"
			maxlength="13"
			:aria-required="requiresTaxpayer"
			:placeholder="__('Enter RNC or Cédula')"
			class="w-full h-8 border border-indigo-300 rounded-lg px-2 text-sm bg-white"
		/>
		<div class="grid grid-cols-2 gap-2 mt-2">
			<button
				type="button"
				data-testid="dgii-lookup-button"
				:disabled="lookupDisabled || lookupLoading"
				:aria-label="lookupLoading ? __('Searching...') : __('Validate RNC/Cédula')"
				class="dgii-lookup-button inline-flex min-h-11 w-full min-w-0 items-center justify-center gap-2 rounded-lg border border-pos-action px-2 py-2 text-center text-xs font-bold leading-tight text-white shadow-md transition focus:outline-none focus:ring-2 focus:ring-pos-action focus:ring-offset-1 disabled:cursor-not-allowed disabled:opacity-70 sm:text-sm"
				@click="$emit('lookup')"
			>
				<svg
					aria-hidden="true"
					viewBox="0 0 24 24"
					fill="none"
					stroke="currentColor"
					stroke-width="2"
					stroke-linecap="round"
					stroke-linejoin="round"
					class="h-4 w-4 shrink-0"
					:class="{ 'animate-spin': lookupLoading }"
				>
					<circle cx="11" cy="11" r="7" />
					<path d="m20 20-4-4" />
				</svg>
				<span>{{ lookupLoading ? __('Searching...') : __('Validate RNC/Cédula') }}</span>
			</button>
			<button
				type="button"
				data-testid="dgii-update-button"
				:disabled="updateDisabled || updateLoading"
				:aria-label="updateButtonLabel"
				:title="
					canUpdateRegistry
						? ''
						: __('Only users who can create POS invoices can update the DGII list')
				"
				class="inline-flex min-h-11 w-full min-w-0 items-center justify-center gap-2 rounded-lg border border-pos-action px-2 py-2 text-center text-xs font-bold leading-tight text-white shadow-md transition hover:shadow-lg focus:outline-none focus:ring-2 focus:ring-pos-action focus:ring-offset-1 disabled:cursor-not-allowed disabled:opacity-70 sm:text-sm"
				style="background: linear-gradient(135deg, #0f766e 0%, #047857 100%); color: #ffffff; font-size: 13px; font-weight: 700; line-height: 1.25; box-shadow: 0 3px 8px rgba(4, 120, 87, 0.24)"
				@click="$emit('update')"
			>
				<svg
					aria-hidden="true"
					viewBox="0 0 24 24"
					fill="none"
					stroke="currentColor"
					stroke-width="2"
					stroke-linecap="round"
					stroke-linejoin="round"
					class="h-4 w-4 shrink-0"
					:class="{ 'animate-spin': updateLoading }"
				>
					<path d="M20 7v5h-5M4 17v-5h5" />
					<path d="M5.6 9a7 7 0 0 1 11.6-2.6L20 12M4 12l2.8 5.6A7 7 0 0 0 18.4 15" />
				</svg>
				<span>{{ updateButtonLabel }}</span>
			</button>
		</div>
		<slot />
	</div>
</template>

<script setup>
import { computed } from "vue"
import { __ } from "@/utils/translation"

const props = defineProps({
	canUpdateRegistry: {
		type: Boolean,
		default: false,
	},
	taxId: {
		type: String,
		default: "",
	},
	requiresTaxpayer: {
		type: Boolean,
		default: false,
	},
	registryAvailable: {
		type: Boolean,
		default: false,
	},
	lookupLoading: {
		type: Boolean,
		default: false,
	},
	lookupDisabled: {
		type: Boolean,
		default: false,
	},
	updateLoading: {
		type: Boolean,
		default: false,
	},
	updateDisabled: {
		type: Boolean,
		default: false,
	},
})

const emit = defineEmits(["lookup", "update", "update:taxId", "tax-id-input"])

function onTaxIdInput(event) {
	emit("update:taxId", event.target.value)
	emit("tax-id-input")
}

const updateButtonLabel = computed(() => {
	if (props.updateLoading) return __("Starting...")
	return props.registryAvailable ? __("Update DGII list") : __("Download DGII list")
})
</script>

<style scoped>
.dgii-lookup-button {
	background: linear-gradient(135deg, #2563eb 0%, #1d4ed8 100%);
	color: #ffffff;
	font-size: 13px;
	font-weight: 700;
	line-height: 1.25;
	box-shadow: 0 3px 8px rgba(29, 78, 216, 0.24);
}

.dgii-lookup-button:not(:disabled):hover {
	background: linear-gradient(135deg, #1d4ed8 0%, #1e40af 100%);
	box-shadow: 0 5px 12px rgba(29, 78, 216, 0.32);
	transform: translateY(-1px);
}
</style>