import { describe, expect, it, vi } from "vitest";

import { openPOSFlowAssistant, POS_FLOW_AGENT } from "../flowAssistant.js";

describe("openPOSFlowAssistant", () => {
	it("creates and opens a session with the POS product agent", async () => {
		const callApi = vi.fn().mockResolvedValue({ message: { name: "flow-session-1" } });
		const flowLauncher = { open: vi.fn() };

		await expect(openPOSFlowAssistant(callApi, flowLauncher)).resolves.toBe("flow-session-1");

		expect(callApi).toHaveBeenCalledWith("frappe.flow.api.create_session", {
			agent: POS_FLOW_AGENT,
		});
		expect(flowLauncher.open).toHaveBeenCalledWith({ session: "flow-session-1" });
	});

	it("waits for the launcher to initialize before creating a session", async () => {
		const callApi = vi.fn().mockResolvedValue({ message: { name: "flow-session-2" } });
		const launcherState = { current: null };
		const flowLauncher = { open: vi.fn() };
		const pending = openPOSFlowAssistant(callApi, () => launcherState.current, {
			timeoutMs: 100,
			pollIntervalMs: 1,
		});

		launcherState.current = flowLauncher;

		await expect(pending).resolves.toBe("flow-session-2");
		expect(flowLauncher.open).toHaveBeenCalledWith({ session: "flow-session-2" });
	});

	it("does not create an orphaned session when Flow is not mounted", async () => {
		const callApi = vi.fn();

		await expect(openPOSFlowAssistant(callApi, null, { timeoutMs: 0 })).rejects.toThrow(
			"Flow launcher is unavailable"
		);

		expect(callApi).not.toHaveBeenCalled();
	});
});