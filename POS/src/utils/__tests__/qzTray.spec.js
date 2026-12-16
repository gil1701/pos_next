/**
 * @vitest-environment jsdom
 */
import { beforeEach, describe, expect, it, vi } from "vitest"

const { qzMock } = vi.hoisted(() => ({
	qzMock: {
		websocket: { isActive: vi.fn(), connect: vi.fn() },
		configs: { create: vi.fn() },
		print: vi.fn(),
	},
}))

vi.mock("qz-tray", () => ({ default: qzMock }))
vi.mock("@/utils/apiWrapper", () => ({ call: vi.fn() }))

const { printHTML } = await import("../qzTray")

describe("QZ Tray paper sizing", () => {
	beforeEach(() => {
		localStorage.setItem("pos_qz_printer_name", "Test Printer")
		qzMock.websocket.isActive.mockReturnValue(true)
		qzMock.configs.create.mockReset().mockReturnValue("test-config")
		qzMock.print.mockReset().mockResolvedValue(undefined)
	})

	it("uses printer media settings when no paper width is supplied", async () => {
		await printHTML("<html><body>Receipt</body></html>")

		expect(qzMock.configs.create).toHaveBeenCalledWith(
			"Test Printer",
			expect.not.objectContaining({ size: expect.anything(), units: expect.anything() }),
		)
		expect(qzMock.print).toHaveBeenCalledWith("test-config", [
			expect.objectContaining({ data: "<html><body>Receipt</body></html>" }),
		])
	})
})