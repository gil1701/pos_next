export function normalizeDgiiEncfStatus(result) {
	if (!result || typeof result !== "object" || Array.isArray(result)) {
		return {};
	}

	if ("installed" in result || "global_enabled" in result || "enabled" in result) {
		return result;
	}

	const wrappedStatus = result.message;
	if (wrappedStatus && typeof wrappedStatus === "object" && !Array.isArray(wrappedStatus)) {
		return wrappedStatus;
	}

	return {};
}