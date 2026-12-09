export const POS_FLOW_AGENT = "pos_next/POS Product Assistant";

const FLOW_LAUNCHER_TIMEOUT_MS = 5000;
const FLOW_LAUNCHER_POLL_INTERVAL_MS = 50;

export async function openPOSFlowAssistant(
	callApi,
	flowLauncherSource,
	{ timeoutMs = FLOW_LAUNCHER_TIMEOUT_MS, pollIntervalMs = FLOW_LAUNCHER_POLL_INTERVAL_MS } = {}
) {
	const getFlowLauncher =
		typeof flowLauncherSource === "function" ? flowLauncherSource : () => flowLauncherSource;
	const deadline = Date.now() + timeoutMs;
	let flowLauncher;

	do {
		flowLauncher = getFlowLauncher();
		if (typeof flowLauncher?.open === "function") break;
		if (Date.now() >= deadline) throw new Error("Flow launcher is unavailable");
		await new Promise((resolve) => setTimeout(resolve, pollIntervalMs));
	} while (Date.now() <= deadline);

	const response = await callApi("frappe.flow.api.create_session", {
		agent: POS_FLOW_AGENT,
	});
	const session = response?.message || response;
	const sessionId = session?.name || session?.session_id;
	if (!sessionId) {
		throw new Error("Flow did not return a session id");
	}

	flowLauncher.open({ session: sessionId });
	return sessionId;
}