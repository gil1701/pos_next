<template>
	<Dialog v-model="open" :options="{ title: __('Pay Supplier Invoice'), size: 'xl' }">
		<template #body-content>
			<div class="flex flex-col gap-4">
				<div class="rounded-lg border border-amber-200 bg-amber-50 p-3 text-sm text-amber-900">
					{{
						__(
							"This posts an ERPNext Payment Entry against Accounts Payable and reduces the selected cash account. It is not a POS expense."
						)
					}}
				</div>

				<div v-if="isOffline" class="rounded-lg bg-red-50 p-3 text-sm text-red-700">
					{{
						__(
							"Supplier payments require a live connection and cannot be recorded offline."
						)
					}}
				</div>

				<div class="flex gap-2">
					<input
						v-model="searchText"
						type="search"
						class="min-w-0 flex-1 rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-200"
						:placeholder="__('Search invoice or supplier')"
						:disabled="isLoading || isSubmitting || isOffline"
						@keydown.enter.prevent="searchInvoices"
					/>
					<Button
						variant="subtle"
						:loading="isLoading"
						:disabled="isLoading || isSubmitting || isOffline"
						@click="searchInvoices"
					>
						{{ __("Search") }}
					</Button>
				</div>

				<div>
					<label class="mb-1 block text-sm font-medium text-gray-700">
						{{ __("Purchase Invoice") }}
					</label>
					<select
						v-model="selectedInvoiceName"
						class="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-200"
						:disabled="isLoading || isSubmitting || isOffline"
						@change="handleInvoiceChange"
					>
						<option value="">{{ __("Select an outstanding invoice") }}</option>
						<option v-for="invoice in invoices" :key="invoice.name" :value="invoice.name">
							{{ invoice.name }} · {{ invoice.supplier_name || invoice.supplier }} ·
							{{ formatCurrency(invoice.outstanding_amount) }}
						</option>
					</select>
					<p v-if="!isLoading && !invoices.length" class="mt-1 text-xs text-gray-500">
						{{ __("No outstanding company-currency Purchase Invoices found.") }}
					</p>
				</div>

				<div v-if="selectedInvoice" class="grid grid-cols-2 gap-3 rounded-lg bg-gray-50 p-3">
					<div>
						<p class="text-xs uppercase text-gray-500">{{ __("Supplier") }}</p>
						<p class="mt-1 text-sm font-medium text-gray-900">
							{{ selectedInvoice.supplier_name || selectedInvoice.supplier }}
						</p>
					</div>
					<div class="text-end">
						<p class="text-xs uppercase text-gray-500">{{ __("Outstanding") }}</p>
						<p class="mt-1 text-sm font-semibold text-gray-900">
							{{ formatCurrency(selectedInvoice.outstanding_amount) }}
						</p>
					</div>
				</div>

				<div class="grid grid-cols-1 gap-3 sm:grid-cols-2">
					<div>
						<label class="mb-1 block text-sm font-medium text-gray-700">
							{{ __("Cash Payment Method") }}
						</label>
						<select
							v-model="modeOfPayment"
							class="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-200"
							:disabled="isLoading || isSubmitting || isOffline"
						>
							<option value="">{{ __("Select a cash method") }}</option>
							<option
								v-for="method in paymentMethods"
								:key="method.mode_of_payment"
								:value="method.mode_of_payment"
							>
								{{ method.mode_of_payment }}
							</option>
						</select>
					</div>
					<div>
						<label class="mb-1 block text-sm font-medium text-gray-700">
							{{ __("Amount ({0})", [companyCurrency]) }}
						</label>
						<input
							v-model="amount"
							type="number"
							min="0.01"
							:step="amountStep"
							:max="selectedInvoice?.outstanding_amount || undefined"
							class="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-200"
							:disabled="!selectedInvoice || isSubmitting || isOffline"
						/>
					</div>
				</div>

				<div>
					<label class="mb-1 block text-sm font-medium text-gray-700">
						{{ __("Remarks") }}
					</label>
					<textarea
						v-model="remarks"
						rows="2"
						class="w-full rounded-lg border border-gray-300 px-3 py-2 text-sm focus:border-blue-500 focus:outline-none focus:ring-2 focus:ring-blue-200"
						:placeholder="__('Optional payment note')"
						:disabled="isSubmitting || isOffline"
					/>
				</div>

				<p v-if="errorMessage" class="rounded-lg bg-red-50 p-3 text-sm text-red-700">
					{{ errorMessage }}
				</p>

				<div class="flex justify-end gap-2 border-t border-gray-100 pt-4">
					<Button variant="subtle" :disabled="isSubmitting" @click="close">
						{{ __("Cancel") }}
					</Button>
					<Button
						variant="solid"
						theme="blue"
						:loading="isSubmitting"
						:disabled="!canSubmit"
						@click="submitPayment"
					>
						{{ __("Post Supplier Payment") }}
					</Button>
				</div>
			</div>
		</template>
	</Dialog>
</template>

<script setup>
import { computed, ref, watch } from "vue";
import { Button, Dialog } from "frappe-ui";
import { useToast } from "@/composables/useToast";
import { call } from "@/utils/apiWrapper";
import { formatCurrencyNumber } from "@/utils/currency";

const props = defineProps({
	modelValue: { type: Boolean, default: false },
	posProfile: { type: String, default: "" },
	posOpeningShift: { type: String, default: "" },
	currency: { type: String, default: "DOP" },
	isOffline: { type: Boolean, default: false },
});

const emit = defineEmits(["update:modelValue", "payment-created"]);
const { showError, showSuccess } = useToast();
const open = computed({
	get: () => props.modelValue,
	set: (value) => emit("update:modelValue", value),
});
const invoices = ref([]);
const paymentMethods = ref([]);
const selectedInvoiceName = ref("");
const modeOfPayment = ref("");
const amount = ref("");
const remarks = ref("");
const searchText = ref("");
const companyCurrency = ref(props.currency);
const isLoading = ref(false);
const isSubmitting = ref(false);
const errorMessage = ref("");
const requestId = ref(createRequestId());
const selectedInvoice = computed(
	() => invoices.value.find((invoice) => invoice.name === selectedInvoiceName.value) || null,
);
const amountStep = computed(() => "0.01");
const canSubmit = computed(() => {
	const value = Number(amount.value);
	return (
		!props.isOffline &&
		!isLoading.value &&
		!isSubmitting.value &&
		Boolean(selectedInvoice.value) &&
		Boolean(modeOfPayment.value) &&
		Number.isFinite(value) &&
		value > 0 &&
		value <= Number(selectedInvoice.value?.outstanding_amount || 0)
	);
});

watch(
	() => props.modelValue,
	(opened) => {
		if (opened) loadDialogData();
		else errorMessage.value = "";
	},
);

function createRequestId() {
	if (globalThis.crypto?.randomUUID) return globalThis.crypto.randomUUID();
	return `${Date.now().toString(36)}-${Math.random().toString(36).slice(2)}-${Math.random()
		.toString(36)
		.slice(2)}`;
}

function unwrapResponse(result) {
	if (result?.message && typeof result.message === "object") return result.message;
	return result || {};
}

async function loadDialogData() {
	if (props.isOffline || !props.posProfile || !props.posOpeningShift) return;
	isLoading.value = true;
	errorMessage.value = "";
	selectedInvoiceName.value = "";
	amount.value = "";
	searchText.value = "";
	remarks.value = "";
	try {
		const result = await call("pos_next.api.supplier_payments.get_supplier_payment_dialog_data", {
			pos_profile: props.posProfile,
			pos_opening_shift: props.posOpeningShift,
		});
		const data = unwrapResponse(result);
		invoices.value = data.purchase_invoices || [];
		paymentMethods.value = data.payment_methods || [];
		companyCurrency.value = data.company_currency || props.currency;
		modeOfPayment.value ||= paymentMethods.value[0]?.mode_of_payment || "";
	} catch (error) {
		errorMessage.value = error?.message || __("Could not load supplier invoices");
	} finally {
		isLoading.value = false;
	}
}

async function searchInvoices() {
	if (props.isOffline || !props.posProfile || !props.posOpeningShift) return;
	isLoading.value = true;
	errorMessage.value = "";
	try {
		const result = await call("pos_next.api.supplier_payments.search_open_purchase_invoices", {
			pos_profile: props.posProfile,
			pos_opening_shift: props.posOpeningShift,
			txt: searchText.value,
		});
		const data = unwrapResponse(result);
		invoices.value = Array.isArray(data) ? data : data.purchase_invoices || [];
		if (!invoices.value.some((invoice) => invoice.name === selectedInvoiceName.value)) {
			selectedInvoiceName.value = "";
			amount.value = "";
		}
	} catch (error) {
		errorMessage.value = error?.message || __("Could not search supplier invoices");
	} finally {
		isLoading.value = false;
	}
}

function handleInvoiceChange() {
	amount.value = selectedInvoice.value?.outstanding_amount ?? "";
	errorMessage.value = "";
}

function formatCurrency(value) {
	return formatCurrencyNumber(Number(value || 0));
}

function close() {
	if (!isSubmitting.value) open.value = false;
}

async function submitPayment() {
	if (!canSubmit.value) return;
	isSubmitting.value = true;
	errorMessage.value = "";
	try {
		const result = await call("pos_next.api.supplier_payments.create_supplier_payment", {
			pos_profile: props.posProfile,
			pos_opening_shift: props.posOpeningShift,
			purchase_invoice: selectedInvoice.value.name,
			amount: Number(amount.value),
			mode_of_payment: modeOfPayment.value,
			request_id: requestId.value,
			remarks: remarks.value,
		});
		const payment = unwrapResponse(result);
		showSuccess(payment.message || __("Supplier payment posted successfully"));
		emit("payment-created", payment);
		requestId.value = createRequestId();
		open.value = false;
	} catch (error) {
		errorMessage.value = error?.message || __("Failed to post supplier payment");
		showError(errorMessage.value);
	} finally {
		isSubmitting.value = false;
	}
}
</script>