import { readFileSync } from "node:fs"
import path from "node:path"
import { describe, expect, it } from "vitest"

const scriptPath = path.resolve(__dirname, "../../../../pos_next/public/js/pos_settings.js")

describe("POS Settings Desk form script", () => {
	it("registers the supported-language query for the Table MultiSelect field", () => {
		const handlers = {}
		const frappe = {
			ui: {
				form: {
					on(doctype, events) {
						handlers[doctype] = events
					},
				},
			},
		}
		const source = readFileSync(scriptPath, "utf8")
		new Function("frappe", source)(frappe)

		const queries = []
		handlers["POS Settings"].setup({
			set_query(...args) {
				queries.push(args)
			},
		})

		expect(queries).toHaveLength(1)
		expect(queries[0]).toHaveLength(2)
		expect(queries[0][0]).toBe("allowed_locales")
		expect(queries[0][1]()).toEqual({
			filters: {
				name: ["in", ["en", "es"]],
			},
		})
	})
})