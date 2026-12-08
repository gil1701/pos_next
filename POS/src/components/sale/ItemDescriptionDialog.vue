<template>
	<Dialog
		v-model="isOpen"
		:options="{ title: item?.item_name || __('Description'), size: '2xl' }"
	>
		<template #body-content>
			<div v-if="item" class="space-y-4 py-2">
				<div class="flex items-center gap-3">
					<img
						v-if="item.image"
						:src="item.image"
						:alt="item.item_name"
						class="h-16 w-16 rounded-lg object-cover"
					/>
					<div>
						<h2 class="text-base font-semibold text-gray-900">{{ item.item_name }}</h2>
						<p class="text-sm text-gray-500" dir="ltr">{{ item.item_code }}</p>
					</div>
				</div>

				<section class="rounded-lg border border-gray-200 bg-gray-50 p-4">
					<h3 class="mb-2 text-sm font-semibold text-gray-800">
						{{ __("Description") }}
					</h3>
					<div
						v-if="sanitizedDescription"
						class="description-content max-h-[60vh] overflow-y-auto break-words text-sm leading-relaxed text-gray-700"
						dir="auto"
						v-html="sanitizedDescription"
					></div>
					<p v-else class="text-sm text-gray-500">
						{{ __("No description available for this item.") }}
					</p>
				</section>
			</div>
		</template>

		<template #actions>
			<div class="flex w-full justify-end gap-2">
				<button
					type="button"
					class="pos-btn pos-btn-outline"
					@click="close"
				>
					{{ __("Back") }}
				</button>
				<button
					type="button"
					class="pos-btn pos-btn-primary"
					:disabled="!item"
					@click="addToCart"
				>
					{{ __("Add to Cart") }}
				</button>
			</div>
		</template>
	</Dialog>
</template>

<script setup>
import DOMPurify from "dompurify";
import { Dialog } from "frappe-ui";
import { computed } from "vue";

const props = defineProps({
	modelValue: Boolean,
	item: {
		type: Object,
		default: null,
	},
});

const emit = defineEmits(["update:modelValue", "add-item"]);

const isOpen = computed({
	get: () => props.modelValue,
	set: (value) => emit("update:modelValue", value),
});

const sanitizedDescription = computed(() => DOMPurify.sanitize(props.item?.description || ""));

function close() {
	isOpen.value = false;
}

function addToCart() {
	if (props.item) {
		emit("add-item", props.item);
	}
}
</script>