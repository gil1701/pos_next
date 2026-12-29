<template>
	<Teleport to="body">
		<div
			v-if="modelValue"
			class="quotation-management-screen flex flex-col"
			role="dialog"
			aria-modal="true"
			aria-labelledby="quotation-screen-title"
			data-testid="quotation-management"
		>
		<header class="quotation-management-header flex items-center justify-between px-4 py-3 sm:px-6">
			<div class="flex min-w-0 items-center gap-3">
				<button
					v-if="selectedQuotation"
					type="button"
					@click="selectedQuotation = null"
					class="flex h-10 w-10 shrink-0 items-center justify-center rounded-lg text-slate-600 hover:bg-slate-100"
					:aria-label="__('Back to quotations')"
					data-testid="quotation-back"
				>
					<FeatherIcon name="arrow-left" class="h-5 w-5" />
				</button>
				<div class="flex h-10 w-10 shrink-0 items-center justify-center rounded-xl bg-indigo-50 text-indigo-700">
					<FeatherIcon name="file-text" class="h-5 w-5" />
				</div>
				<div class="min-w-0">
					<h1 id="quotation-screen-title" class="truncate text-lg font-bold text-slate-900">
						{{ selectedQuotation ? selectedQuotation.name : __('Quotations') }}
					</h1>
					<p class="text-xs text-slate-500">
						{{ selectedQuotation ? __('Quotation details') : __('Available quotations') }}
					</p>
				</div>
			</div>
			<div class="flex shrink-0 items-center gap-2">
				<button
					type="button"
					@click="emit('create-quotation')"
					:disabled="isOffline || creating"
					class="quotation-create-button inline-flex h-10 items-center gap-2 rounded-lg px-3 text-sm font-semibold shadow-sm disabled:cursor-not-allowed disabled:opacity-50"
					:title="isOffline ? __('Connect to the internet to create a quotation') : __('Create quotation')"
					data-testid="quotation-create"
				>
					<FeatherIcon
						:name="creating ? 'loader' : 'file-plus'"
						:class="['h-4 w-4', creating ? 'animate-spin' : '']"
					/>
					<span class="quotation-create-label">{{ __('Create quotation') }}</span>
				</button>
				<button
					type="button"
					@click="close"
					class="quotation-close-button flex h-10 shrink-0 items-center justify-center gap-2 rounded-lg px-3 text-sm font-semibold"
					:aria-label="__('Close')"
					data-testid="quotation-close"
				>
					<FeatherIcon name="x" class="h-5 w-5" />
					<span>{{ __('Close') }}</span>
				</button>
			</div>
		</header>

		<main class="quotation-management-main min-h-0 w-full flex-1 overflow-y-auto overscroll-contain p-3 sm:p-5 lg:p-6">
			<div v-if="!selectedQuotation" class="flex w-full flex-col gap-4">
				<form class="flex gap-2" @submit.prevent="loadQuotations">
					<div class="relative min-w-0 flex-1">
						<FeatherIcon
							name="search"
							class="pointer-events-none absolute start-3 top-1/2 h-4 w-4 -translate-y-1/2 text-slate-400"
						/>
						<input
							v-model="search"
							type="search"
							:placeholder="__('Search quotations')"
							class="h-11 w-full rounded-lg border border-slate-300 bg-white ps-10 pe-3 text-sm text-slate-900 outline-none focus:border-indigo-500 focus:ring-2 focus:ring-indigo-100"
							data-testid="quotation-search"
						/>
					</div>
					<button
						type="submit"
						:disabled="loading || isOffline"
						class="flex h-11 shrink-0 items-center gap-2 rounded-lg border border-slate-300 bg-white px-3 text-sm font-semibold text-slate-700 hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50"
						data-testid="quotation-refresh"
					>
						<FeatherIcon name="refresh-cw" :class="['h-4 w-4', loading ? 'animate-spin' : '']" />
						<span class="hidden sm:inline">{{ __('Refresh') }}</span>
					</button>
				</form>

				<div v-if="isOffline" role="status" class="rounded-lg border border-amber-200 bg-amber-50 px-4 py-3 text-sm text-amber-900">
					{{ __('Connect to the internet to load quotations') }}
				</div>

				<div v-else-if="loading" class="flex min-h-48 items-center justify-center text-sm text-slate-500">
					<FeatherIcon name="loader" class="me-2 h-5 w-5 animate-spin" />
					{{ __('Loading quotations') }}
				</div>

				<div v-else-if="quotations.length === 0" class="flex min-h-56 flex-col items-center justify-center rounded-2xl border border-dashed border-slate-300 bg-white px-6 text-center">
					<div class="mb-3 flex h-14 w-14 items-center justify-center rounded-full bg-indigo-50 text-indigo-500">
						<FeatherIcon name="file-text" class="h-7 w-7" />
					</div>
					<p class="font-semibold text-slate-800">{{ __('No available quotations') }}</p>
					<p class="mt-1 text-sm text-slate-500">{{ __('Submitted quotations for this POS Profile will appear here') }}</p>
					<div class="mt-5 flex flex-wrap items-center justify-center gap-3">
						<button
							type="button"
							@click="emit('create-quotation')"
							:disabled="isOffline || creating"
							class="quotation-empty-create-button inline-flex min-h-11 items-center justify-center gap-2 rounded-lg px-5 py-2.5 text-sm font-bold text-white shadow-md transition-colors disabled:cursor-not-allowed disabled:opacity-50"
							style="background-color: var(--pos-action); color: #fff"
							:title="isOffline ? __('Connect to the internet to create a quotation') : __('Create quotation')"
							data-testid="quotation-empty-create"
						>
							<FeatherIcon :name="creating ? 'loader' : 'file-plus'" :class="['h-4 w-4', creating ? 'animate-spin' : '']" />
							<span>{{ __('Create quotation') }}</span>
						</button>
						<button
							type="button"
							@click="close"
							class="quotation-empty-close-button inline-flex min-h-11 items-center justify-center rounded-lg border border-slate-300 bg-white px-5 py-2.5 text-sm font-semibold text-slate-700 shadow-sm hover:bg-slate-50"
							data-testid="quotation-empty-close"
						>
							{{ __('Close') }}
						</button>
					</div>
				</div>

				<div v-else class="quotation-list-panel overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
					<div class="hidden grid-cols-[minmax(9rem,1.3fr)_minmax(8rem,1fr)_minmax(8rem,1fr)_minmax(8rem,1fr)_auto_auto] gap-4 border-b border-slate-200 bg-slate-50 px-4 py-3 text-xs font-semibold uppercase tracking-wide text-slate-500 sm:grid">
						<span>{{ __('Quotation No.') }}</span>
						<span>{{ __('Customer') }}</span>
						<span>{{ __('Date') }}</span>
						<span>{{ __('Time') }}</span>
						<span class="text-end">{{ __('Amount') }}</span>
						<span class="text-end">{{ __('Actions') }}</span>
					</div>
					<div
						v-for="quotation in quotations"
						:key="quotation.name"
						class="grid grid-cols-1 gap-2 border-b border-slate-100 px-4 py-3 transition-colors last:border-b-0 hover:bg-indigo-50/60 sm:grid-cols-[minmax(9rem,1.3fr)_minmax(8rem,1fr)_minmax(8rem,1fr)_minmax(8rem,1fr)_auto_auto] sm:items-center sm:gap-4"
					>
						<button
							type="button"
							@click="openQuotation(quotation)"
							class="grid w-full grid-cols-1 gap-1 text-start sm:col-span-5 sm:grid-cols-[minmax(9rem,1.3fr)_minmax(8rem,1fr)_minmax(8rem,1fr)_minmax(8rem,1fr)_auto] sm:items-center sm:gap-4"
							:data-testid="`quotation-row-${quotation.name}`"
						>
							<span class="font-semibold text-indigo-700" dir="auto">{{ quotation.name }}</span>
							<span class="truncate text-sm text-slate-700" dir="auto">{{ quotation.customer_name || quotation.customer }}</span>
							<span class="text-sm text-slate-600"><span class="font-medium text-slate-500 sm:hidden">{{ __('Date') }}: </span>{{ formatDate(quotation.transaction_date) }}</span>
							<span class="text-sm text-slate-600"><span class="font-medium text-slate-500 sm:hidden">{{ __('Time') }}: </span>{{ formatTime(quotation.creation) }}</span>
							<span class="text-start font-bold tabular-nums text-slate-900 sm:text-end"><span class="font-medium text-slate-500 sm:hidden">{{ __('Amount') }}: </span>{{ formatCurrency(quotation.grand_total, quotation.currency) }}</span>
						</button>
						<div class="flex justify-end gap-2 sm:col-start-6 sm:row-start-1">
							<button
								type="button"
								@click.stop="editQuotation(quotation)"
								:disabled="isOffline"
								class="inline-flex min-h-10 items-center justify-center gap-2 rounded-lg border border-blue-200 bg-blue-50 px-3 text-sm font-semibold text-blue-800 hover:bg-blue-100 disabled:cursor-not-allowed disabled:opacity-50"
								:title="isOffline ? __('Connect to the internet to edit a quotation') : __('Edit quotation')"
								:aria-label="__('Edit quotation {0}', { 0: quotation.name })"
								:data-testid="`quotation-edit-${quotation.name}`"
							>
								<FeatherIcon name="edit-2" class="h-4 w-4" />
								<span class="hidden lg:inline">{{ __('Edit') }}</span>
							</button>
							<button
								type="button"
								@click.stop="deleteQuotation(quotation)"
								:disabled="isOffline || deleting"
								class="quotation-delete-button inline-flex min-h-10 items-center justify-center gap-2 rounded-lg border px-3 text-sm font-semibold shadow-sm transition-colors disabled:cursor-not-allowed disabled:opacity-50"
								:title="isOffline ? __('Connect to the internet to delete a quotation') : __('Delete quotation')"
								:aria-label="__('Delete quotation {0}', { 0: quotation.name })"
								:data-testid="`quotation-delete-${quotation.name}`"
							>
								<FeatherIcon :name="deleting ? 'loader' : 'trash-2'" :class="['h-4 w-4', deleting ? 'animate-spin' : '']" />
								<span class="hidden lg:inline">{{ __('Delete') }}</span>
							</button>
						</div>
					</div>
				</div>
			</div>

			<div v-else class="mx-auto w-full max-w-6xl space-y-4">
				<section class="rounded-xl border border-slate-200 bg-white p-4 shadow-sm sm:p-5">
					<div class="grid gap-4 sm:grid-cols-2">
						<div>
							<p class="text-xs font-semibold uppercase tracking-wide text-slate-500">{{ __('Customer') }}</p>
							<p class="mt-1 font-semibold text-slate-900" dir="auto">{{ selectedQuotation.customer_name || selectedQuotation.customer }}</p>
						</div>
						<div>
							<p class="text-xs font-semibold uppercase tracking-wide text-slate-500">{{ __('Date and time') }}</p>
							<p class="mt-1 font-medium text-slate-800">{{ formatDate(selectedQuotation.transaction_date) }} · {{ formatTime(selectedQuotation.creation) }}</p>
						</div>
						<div>
							<p class="text-xs font-semibold uppercase tracking-wide text-slate-500">{{ __('Valid Until') }}</p>
							<p class="mt-1 font-medium text-slate-800">{{ formatDate(selectedQuotation.valid_till) }}</p>
						</div>
						<div>
							<p class="text-xs font-semibold uppercase tracking-wide text-slate-500">{{ __('Status') }}</p>
							<p class="mt-1 inline-flex rounded-full bg-emerald-50 px-2.5 py-1 text-xs font-semibold text-emerald-700">{{ selectedQuotation.status }}</p>
						</div>
					</div>
				</section>

				<section class="overflow-hidden rounded-xl border border-slate-200 bg-white shadow-sm">
					<div class="border-b border-slate-200 px-4 py-3 sm:px-5">
						<h2 class="font-semibold text-slate-900">{{ __('Quotation items') }}</h2>
					</div>
					<div class="divide-y divide-slate-100">
						<div v-for="item in selectedQuotation.items || []" :key="item.name" class="flex items-start justify-between gap-4 px-4 py-3 sm:px-5">
							<div class="min-w-0">
								<p class="font-medium text-slate-900" dir="auto">{{ item.item_name || item.item_code }}</p>
								<p class="text-xs text-slate-500" dir="auto">{{ item.item_code }} · {{ item.qty }} {{ item.uom }}</p>
							</div>
							<div class="shrink-0 text-end">
								<p class="font-semibold tabular-nums text-slate-900">{{ formatCurrency(item.amount, selectedQuotation.currency) }}</p>
								<p class="text-xs text-slate-500">{{ formatCurrency(item.rate, selectedQuotation.currency) }} × {{ item.qty }}</p>
							</div>
						</div>
					</div>
					<div class="flex items-center justify-between gap-4 border-t border-slate-200 bg-slate-50 px-4 py-4 sm:px-5">
						<span class="font-semibold text-slate-700">{{ __('Grand Total') }}</span>
						<span class="text-xl font-bold tabular-nums text-indigo-700">{{ formatCurrency(selectedQuotation.total, selectedQuotation.currency) }}</span>
					</div>
				</section>

				<div class="flex flex-col-reverse gap-2 sm:flex-row sm:justify-end">
					<button type="button" @click="selectedQuotation = null" class="min-h-11 rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 hover:bg-slate-100" data-testid="quotation-detail-back">
						{{ __('Back to quotations') }}
					</button>
					<button
						type="button"
						@click="printQuotation"
						:disabled="isOffline"
						class="inline-flex min-h-11 items-center justify-center gap-2 rounded-lg border border-slate-300 bg-white px-4 py-2 text-sm font-semibold text-slate-700 shadow-sm hover:bg-slate-100 disabled:cursor-not-allowed disabled:opacity-50"
						:title="isOffline ? __('Connect to the internet to print a quotation') : __('Print quotation')"
						data-testid="quotation-print"
					>
						<FeatherIcon name="printer" class="h-4 w-4" />
						{{ __('Print quotation') }}
					</button>
					<button
						type="button"
						@click="deleteQuotation()"
						:disabled="isOffline || deleting"
						class="quotation-delete-button inline-flex min-h-11 items-center justify-center gap-2 rounded-lg border px-4 py-2 text-sm font-semibold shadow-sm transition-colors disabled:cursor-not-allowed disabled:opacity-50"
						:title="isOffline ? __('Connect to the internet to delete a quotation') : __('Delete quotation')"
						data-testid="quotation-delete"
					>
						<FeatherIcon :name="deleting ? 'loader' : 'trash-2'" :class="['h-4 w-4', deleting ? 'animate-spin' : '']" />
						{{ __('Delete quotation') }}
					</button>
					<button
						type="button"
						@click="emit('convert-quotation', selectedQuotation)"
						:disabled="isOffline || converting"
						class="quotation-convert-button inline-flex min-h-11 items-center justify-center gap-2 rounded-lg border px-5 py-2 text-sm font-bold shadow-sm transition-colors disabled:cursor-not-allowed"
						data-testid="quotation-convert"
					>
						<FeatherIcon v-if="converting" name="loader" class="h-4 w-4 animate-spin" />
						<FeatherIcon v-else name="file-plus" class="h-4 w-4" />
						{{ __('Convert to invoice') }}
					</button>
				</div>
			</div>
		</main>
		</div>
	</Teleport>
</template>

<script setup>
import { call } from "@/utils/apiWrapper"
import { useToast } from "@/composables/useToast"
import { FeatherIcon } from "frappe-ui"
import { onBeforeUnmount, ref, watch } from "vue"
import { __ } from "@/utils/translation"
import { getPrintLanguage } from "@/utils/printLanguage"
import { formatNumber, getSystemLocale } from "@/utils/currency"

const props = defineProps({
	modelValue: { type: Boolean, default: false },
	posProfile: { type: String, default: "" },
	currency: { type: String, default: "DOP" },
	isOffline: { type: Boolean, default: false },
	converting: { type: Boolean, default: false },
	creating: { type: Boolean, default: false },
})

const emit = defineEmits([
	"update:modelValue",
	"create-quotation",
	"convert-quotation",
])
const { showError } = useToast()
const quotations = ref([])
const selectedQuotation = ref(null)
const loading = ref(false)
const deleting = ref(false)
const search = ref("")

watch(
	() => [props.modelValue, props.posProfile, props.isOffline],
	([isOpen]) => {
		if (isOpen) {
			selectedQuotation.value = null
			loadQuotations()
			if (typeof window !== "undefined") {
				window.addEventListener("keydown", handleDialogKeydown)
			}
		} else if (typeof window !== "undefined") {
			window.removeEventListener("keydown", handleDialogKeydown)
		}
	},
	{ immediate: true },
)

onBeforeUnmount(() => {
	if (typeof window !== "undefined") {
		window.removeEventListener("keydown", handleDialogKeydown)
	}
})

function handleDialogKeydown(event) {
	if (event.key === "Escape" && props.modelValue) close()
}

async function loadQuotations() {
	if (!props.modelValue || props.isOffline || !props.posProfile) {
		quotations.value = []
		return
	}

	loading.value = true
	try {
		const result = await call("pos_next.api.quotations.get_quotations", {
			pos_profile: props.posProfile,
			search: search.value.trim() || undefined,
			limit: 100,
		})
		quotations.value = result?.data || result || []
	} catch (error) {
		showError(
			error?.messages?.[0] || error?.message || __("Failed to load quotations"),
		)
		quotations.value = []
	} finally {
		loading.value = false
	}
}

async function openQuotation(quotation) {
	loading.value = true
	try {
		const result = await call("pos_next.api.quotations.get_quotation_detail", {
			quotation_name: quotation.name,
			pos_profile: props.posProfile,
		})
		selectedQuotation.value = result?.data || result
	} catch (error) {
		showError(
			error?.messages?.[0] ||
				error?.message ||
				__("Failed to load quotation details"),
		)
		await loadQuotations()
	} finally {
		loading.value = false
	}
}

function close() {
	selectedQuotation.value = null
	if (typeof window !== "undefined") {
		window.removeEventListener("keydown", handleDialogKeydown)
	}
	emit("update:modelValue", false)
}

function printQuotation() {
	const quotationName = selectedQuotation.value?.name
	if (!quotationName || props.isOffline) return

	const params = new URLSearchParams({
		doctype: "Quotation",
		name: quotationName,
		_lang: getPrintLanguage(),
		trigger_print: 1,
		_t: Date.now(),
	})
	const printWindow = window.open(`/printview?${params}`, "_blank", "width=800,height=600")
	if (!printWindow) showError(__("Allow pop-ups for this site and retry."))
}

function editQuotation(quotation) {
	const quotationName = quotation?.name
	if (!quotationName || props.isOffline) return

	const editWindow = window.open(
		`/app/quotation/${encodeURIComponent(quotationName)}`,
		"_blank",
	)
	if (!editWindow) showError(__("Allow pop-ups for this site and retry."))
}

async function deleteQuotation(quotation = selectedQuotation.value) {
	const quotationName = quotation?.name
	if (!quotationName || props.isOffline || deleting.value) return
	if (
		!window.confirm(
			__("Delete quotation {0}? It will be cancelled and retained in ERPNext for audit.", {
				0: quotationName,
			}),
		)
	) {
		return
	}

	deleting.value = true
	try {
		await call("pos_next.api.quotations.delete_quotation", {
			quotation_name: quotationName,
			pos_profile: props.posProfile,
		})
		if (selectedQuotation.value?.name === quotationName) {
			selectedQuotation.value = null
		}
		await loadQuotations()
	} catch (error) {
		showError(
			error?.messages?.[0] || error?.message || __("Could not delete quotation"),
		)
	} finally {
		deleting.value = false
	}
}

function formatCurrency(amount, currency = props.currency) {
	try {
		return new Intl.NumberFormat(getSystemLocale(), {
			style: "currency",
			currency: currency || "DOP",
		}).format(Number(amount) || 0)
	} catch {
		return `${currency || "DOP"} ${formatNumber(Number(amount) || 0, { minimumFractionDigits: 2, maximumFractionDigits: 2 })}`
	}
}

function toLocalDate(value) {
	if (!value) return null
	const normalized = String(value).replace(" ", "T")
	const date = new Date(normalized)
	return Number.isNaN(date.getTime()) ? null : date
}

function formatDate(value) {
	const date = toLocalDate(value)
	return date
		? new Intl.DateTimeFormat(document.documentElement.lang || "es-DO", {
				dateStyle: "medium",
			}).format(date)
		: "—"
}

function formatTime(value) {
	const date = toLocalDate(value)
	return date
		? new Intl.DateTimeFormat(document.documentElement.lang || "es-DO", {
				hour: "2-digit",
				minute: "2-digit",
			}).format(date)
		: "—"
}
</script>

<style>
.quotation-management-screen {
	position: fixed;
	inset: 0;
	z-index: 300;
	box-sizing: border-box;
	width: 100vw;
	max-width: 100vw;
	height: 100vh;
	height: 100dvh;
	overflow: hidden;
	border: 1px solid #cbd5e1;
	background-color: #edf2f7;
	color: #1d2433;
	box-shadow: 0 12px 36px rgb(15 23 42 / 20%);
}

.quotation-management-header {
	position: relative;
	z-index: 1;
	flex: 0 0 auto;
	min-height: 68px;
	border-bottom: 1px solid #cbd5e1;
	background-color: #fff;
	box-shadow: 0 2px 8px rgb(15 23 42 / 8%);
}

.quotation-management-main {
	background-color: #edf2f7;
}

.quotation-create-button,
.quotation-empty-create-button {
	border: 1px solid #084da4;
	background-color: #0b63ce !important;
	color: #fff !important;
	box-shadow: 0 3px 8px rgb(11 99 206 / 24%);
}

.quotation-create-button:hover:not(:disabled),
.quotation-empty-create-button:hover:not(:disabled) {
	background-color: #0952ab !important;
}

.quotation-create-button:focus-visible,
.quotation-empty-create-button:focus-visible,
.quotation-close-button:focus-visible,
.quotation-empty-close-button:focus-visible {
	outline: 3px solid rgb(11 99 206 / 35%);
	outline-offset: 2px;
}

.quotation-create-button:disabled,
.quotation-empty-create-button:disabled {
	border-color: #94a3b8;
	background-color: #94a3b8 !important;
	box-shadow: none;
}

.quotation-close-button,
.quotation-empty-close-button {
	border: 1px solid #cbd5e1;
	background-color: #fff;
	color: #334155;
	box-shadow: 0 1px 3px rgb(15 23 42 / 12%);
}

.quotation-close-button:hover,
.quotation-empty-close-button:hover {
	border-color: #94a3b8;
	background-color: #f1f5f9;
}

.quotation-list-panel {
	border-color: #cbd5e1;
	box-shadow: 0 3px 10px rgb(15 23 42 / 8%);
}

.quotation-convert-button {
	border-color: #93c5fd;
	background-color: #dbeafe;
	color: #1e3a8a;
}

.quotation-convert-button:hover:not(:disabled) {
	background-color: #bfdbfe;
}

.quotation-convert-button:disabled {
	border-color: #bfdbfe;
	background-color: #dbeafe;
	color: #1e3a8a;
}

.quotation-convert-button:focus-visible {
	outline: 3px solid rgb(59 130 246 / 35%);
	outline-offset: 2px;
}

.quotation-delete-button {
	border-color: #fecaca;
	background-color: #fff1f2;
	color: #b91c1c;
}

.quotation-delete-button:hover:not(:disabled) {
	border-color: #fca5a5;
	background-color: #ffe4e6;
}

.quotation-delete-button:focus-visible {
	outline: 3px solid rgb(220 38 38 / 30%);
	outline-offset: 2px;
}
</style>