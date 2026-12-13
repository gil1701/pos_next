<template>
	<Dialog
		v-model="show"
		:options="{ title: __('Online payment'), size: 'sm' }"
	>
		<template #body-content>
			<div class="space-y-4 p-4">
				<div class="flex items-start gap-3">
					<div
						:class="[
							'flex h-10 w-10 shrink-0 items-center justify-center rounded-full',
							isPaid ? 'bg-green-100 text-green-700' : 'bg-indigo-100 text-indigo-700',
						]"
					>
						<FeatherIcon :name="isPaid ? 'check' : 'globe'" class="h-5 w-5" />
					</div>
					<div class="min-w-0 flex-1">
						<h3 class="font-semibold text-gray-900">
							{{ isPaid ? __('Payment confirmed') : __('Payment request') }}
						</h3>
						<p class="mt-1 text-sm text-gray-600">
							{{
								isPaid
									? __('The gateway confirmed payment for invoice {0}.', [invoiceName])
									: __('Invoice {0} remains outstanding until the gateway confirms payment.', [invoiceName])
							}}
						</p>
					</div>
				</div>

				<div v-if="loading" class="flex items-center gap-2 text-sm text-gray-500">
					<span class="h-4 w-4 animate-spin rounded-full border-b-2 border-indigo-600"></span>
					{{ __('Preparing payment request...') }}
				</div>

				<div v-if="error" class="rounded-lg border border-red-200 bg-red-50 p-3 text-sm text-red-700">
					{{ error }}
				</div>

				<div v-if="paymentRequest" class="rounded-lg border border-gray-200 bg-gray-50 p-3 text-sm">
					<div class="flex justify-between gap-3">
						<span class="text-gray-500">{{ __('Status') }}</span>
						<strong :class="isPaid ? 'text-green-700' : 'text-amber-700'">
							{{ __(paymentRequest.status || 'Requested') }}
						</strong>
					</div>
					<div class="mt-2 flex justify-between gap-3">
						<span class="text-gray-500">{{ isPaid ? __('Payment amount') : __('Amount due') }}</span>
						<strong>{{ formatAmount(paymentRequest.grand_total) }}</strong>
					</div>
				</div>

				<a
					v-if="paymentRequest?.payment_url && !isPaid && !isTerminal"
					:href="paymentRequest.payment_url"
					target="_blank"
					rel="noopener noreferrer"
					class="inline-flex w-full items-center justify-center gap-2 rounded-lg bg-indigo-600 px-4 py-2.5 text-sm font-medium text-white hover:bg-indigo-700"
				>
					<FeatherIcon name="external-link" class="h-4 w-4" />
					{{ __('Open payment page') }}
				</a>

				<p v-if="paymentRequest && !isPaid" class="text-xs text-gray-500">
					{{ __('Payment status is checked automatically. Do not record a manual payment until it is confirmed.') }}
				</p>

				<div class="flex justify-end gap-2">
					<button
						v-if="error || isTerminal"
						:disabled="loading"
						@click="createRequest"
						class="rounded-lg border border-gray-300 bg-white px-3 py-2 text-sm font-medium text-gray-700 hover:bg-gray-50 disabled:opacity-50"
					>
						{{ __('Retry') }}
					</button>
					<button
						@click="show = false"
						class="rounded-lg bg-gray-900 px-3 py-2 text-sm font-medium text-white hover:bg-gray-800"
					>
						{{ __('Close') }}
					</button>
				</div>
			</div>
		</template>
	</Dialog>
</template>

<script setup>
import { Dialog, FeatherIcon, call } from "frappe-ui"
import { computed, onBeforeUnmount, ref, watch } from "vue"
import { formatCurrency } from "@/utils/currency"

const props = defineProps({
	modelValue: Boolean,
	invoiceName: {
		type: String,
		default: "",
	},
	paymentGatewayAccount: {
		type: String,
		default: "",
	},
})

const emit = defineEmits(["update:modelValue", "payment-confirmed"])
const show = computed({
	get: () => props.modelValue,
	set: (value) => emit("update:modelValue", value),
})

const loading = ref(false)
const error = ref("")
const paymentRequest = ref(null)
const isPaid = computed(() => paymentRequest.value?.status === "Paid")
const isTerminal = computed(() => ["Cancelled", "Failed"].includes(paymentRequest.value?.status))
let pollTimer = null
let requestKey = ""
let notifiedPaidRequest = ""

function notifyPaid() {
	if (isPaid.value && paymentRequest.value?.name !== notifiedPaidRequest) {
		notifiedPaidRequest = paymentRequest.value.name
		emit("payment-confirmed", paymentRequest.value)
	}
}

function stopPolling() {
	if (pollTimer) clearInterval(pollTimer)
	pollTimer = null
}

function unwrap(response) {
	return response?.message || response || null
}

async function createRequest() {
	if (!props.invoiceName || !props.paymentGatewayAccount || loading.value) return
	loading.value = true
	error.value = ""
	try {
		const response = await call("pos_next.api.payment_gateways.create_pos_payment_request", {
			invoice_name: props.invoiceName,
			payment_gateway_account: props.paymentGatewayAccount,
		})
		paymentRequest.value = unwrap(response)
		requestKey = `${props.invoiceName}:${props.paymentGatewayAccount}`
		if (!paymentRequest.value?.name) throw new Error(__("The payment request was not returned."))
		notifyPaid()
		startPolling()
	} catch (exception) {
		error.value = exception?.messages?.[0] || exception?.message || __("Could not create the payment request.")
	} finally {
		loading.value = false
	}
}

async function refreshStatus() {
	if (!paymentRequest.value?.name) return
	try {
		const response = await call("pos_next.api.payment_gateways.get_pos_payment_request_status", {
			payment_request_name: paymentRequest.value.name,
		})
		paymentRequest.value = unwrap(response)
		notifyPaid()
		if (isPaid.value || ["Cancelled", "Failed"].includes(paymentRequest.value?.status)) {
			stopPolling()
		}
	} catch {
		// Temporary connection errors do not change the authoritative request status.
	}
}

function startPolling() {
	stopPolling()
	if (!paymentRequest.value?.name || isPaid.value) return
	pollTimer = setInterval(refreshStatus, 3000)
}

function formatAmount(amount) {
	return formatCurrency(Number(amount || 0), paymentRequest.value?.currency)
}

watch(
	() => props.modelValue,
	async (isOpen) => {
		if (!isOpen) {
			stopPolling()
			return
		}
		const nextKey = `${props.invoiceName}:${props.paymentGatewayAccount}`
		if (requestKey === nextKey && paymentRequest.value?.name) {
			await refreshStatus()
			startPolling()
			return
		}
		paymentRequest.value = null
		error.value = ""
		await createRequest()
	},
)

onBeforeUnmount(stopPolling)
</script>