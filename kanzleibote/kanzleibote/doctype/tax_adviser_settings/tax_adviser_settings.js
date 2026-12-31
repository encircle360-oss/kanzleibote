// The settings of a company offer only its own accounts with a number and its own cost centres.

frappe.ui.form.on("Tax Adviser Settings", {
	setup(frm) {
		const accounts = () => ({
			filters: { company: frm.doc.company, is_group: 0, account_number: ["is", "set"] },
		});
		for (const table of ["tax_accounts", "automatic_accounts", "intra_community_accounts"]) {
			frm.set_query(table, accounts);
		}
		frm.set_query("clearing_account", accounts);
		frm.set_query("input_tax_account", "reverse_charge_pairs", accounts);
		frm.set_query("output_tax_account", "reverse_charge_pairs", accounts);
		frm.set_query("cost_center", "cost_centres", () => ({
			filters: { company: frm.doc.company, is_group: 0 },
		}));
	},

	refresh(frm) {
		if (frm.is_new()) {
			return;
		}
		frm.add_custom_button(__("Waiting for the Next Hand-over"), () => show_waiting(frm));
	},

	company(frm) {
		if (!frm.doc.company || (frm.doc.tax_accounts || []).length) {
			return;
		}
		frappe.db
			.get_list("Account", {
				filters: { company: frm.doc.company, account_type: "Tax", is_group: 0, account_number: ["is", "set"] },
				pluck: "name",
				limit: 100,
			})
			.then((names) => frm.set_value("tax_accounts", names.map((account) => ({ account }))));
	},
});

function show_waiting(frm) {
	frappe
		.call({ method: "kanzleibote.api.waiting", type: "GET", args: { company: frm.doc.company } })
		.then(({ message: rows }) => {
			const title = __("Waiting for the Next Hand-over");
			if (!rows.length) {
				frappe.msgprint(__("Nothing waits: no voucher or cancellation was posted into a period already handed over."), title);
				return;
			}
			const lines = rows
				.map(
					(row) =>
						`<tr><td>${frappe.utils.escape_html(row.period)}</td><td>${frappe.utils.escape_html(__(row.kind))}</td><td>${frappe.utils.escape_html(row.voucher)}</td><td>${frappe.utils.escape_html(row.handover)}</td><td>${frappe.utils.escape_html(row.note)}</td></tr>`,
				)
				.join("");
			frappe.msgprint(
				`<p>${__("These go out by themselves with the next regular hand-over, in batches of their own for their periods.")}</p>` +
					`<table class="table table-bordered"><thead><tr><th>${__("Period")}</th><th>${__("Change")}</th><th>${__("Voucher")}</th><th>${__("Covered By")}</th><th>${__("Note")}</th></tr></thead><tbody>${lines}</tbody></table>`,
				title,
			);
		});
}
