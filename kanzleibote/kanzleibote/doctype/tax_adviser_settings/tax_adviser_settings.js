// The settings of a company offer only its own accounts with a number and its own cost centres.

frappe.ui.form.on("Tax Adviser Settings", {
	setup(frm) {
		const accounts = () => ({
			filters: { company: frm.doc.company, is_group: 0, account_number: ["is", "set"] },
		});
		for (const table of ["tax_accounts", "automatic_accounts", "intra_community_accounts"]) {
			frm.set_query("account", table, accounts);
		}
		frm.set_query("clearing_account", accounts);
		frm.set_query("input_tax_account", "reverse_charge_pairs", accounts);
		frm.set_query("output_tax_account", "reverse_charge_pairs", accounts);
		frm.set_query("cost_center", "cost_centres", () => ({
			filters: { company: frm.doc.company, is_group: 0 },
		}));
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
