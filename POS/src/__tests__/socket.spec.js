import { afterEach, describe, expect, it, vi } from "vitest";
import { disconnectSocket, initSocket } from "../socket";
import { io } from "socket.io-client";

vi.mock("socket.io-client", () => ({
	io: vi.fn(() => ({ on: vi.fn(), disconnect: vi.fn() })),
}));

describe("initSocket", () => {
	afterEach(() => {
		disconnectSocket();
		vi.clearAllMocks();
		vi.unstubAllGlobals();
	});

	it("uses the configured socket port for a site accessed on a port", () => {
		vi.stubGlobal("window", { location: { hostname: "example.test", port: "8000" } });

		initSocket("site.test");

		expect(io).toHaveBeenCalledWith(
			`http://example.test:${__POS_SOCKETIO_PORT__}/site.test`,
			expect.objectContaining({ autoConnect: false })
		);
	});

	it("uses the site origin when no explicit port is present", () => {
		vi.stubGlobal("window", { location: { hostname: "example.test", port: "" } });

		initSocket("site.test");

		expect(io).toHaveBeenCalledWith(
			"https://example.test/site.test",
			expect.objectContaining({ autoConnect: false })
		);
	});
});