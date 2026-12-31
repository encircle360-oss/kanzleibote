// The form of a hand-over: Build and Submit run as background jobs on the server (kanzleibote/building.py); the
// findings of a build are shown as a table, and the files of a submitted hand-over are downloaded through the app.

const METHODS = "kanzleibote.api.";

frappe.ui.form.on("Handover", {
	setup(frm) {
		frm.set_query("corrects", () => ({
			filters: { company: frm.doc.company, purpose: "Regular", docstatus: 1 },
		}));
	},

	onload(frm) {
		frappe.realtime.off("kanzleibote_handover_done");
		frappe.realtime.on("kanzleibote_handover_done", (data) => {
			if (data && data.name === frm.doc.name) {
				frm.reload_doc();
			}
		});
	},

	refresh(frm) {
		frm.set_df_property("vouchers", "cannot_add_rows", true);
		render_findings(frm);
		render_files(frm);
		if (frm.is_new()) {
			return;
		}
		if (frm.doc.docstatus === 0) {
			if (frm.doc.build_status === "Built" && !frm.is_dirty()) {
				frm.add_custom_button(__("Build"), () => run(frm, "build"));
				frm.page.set_primary_action(__("Submit"), () => confirm_submit(frm));
			} else if (!frm.is_dirty()) {
				frm.page.set_primary_action(__("Build"), () => run(frm, "build"));
			}
			if (frm.doc.build_status === "Queued") {
				frm.dashboard.set_headline(__("The hand-over is being built; this form reloads when it is done."));
			}
		}
		if (frm.doc.docstatus === 1) {
			if ((frm.doc.files || []).some((row) => row.route === "Download")) {
				frm.add_custom_button(__("Download All Files"), () => download(frm));
			} else if (!(frm.doc.files || []).length) {
				frm.dashboard.set_headline(__("Nothing to hand over in this period."));
			}
			if ((frm.doc.files || []).some((row) => row.route === "Connector")) {
				frm.add_custom_button(__("Deliver to the Connector"), () => deliver(frm, 0));
				frm.add_custom_button(__("Check Delivery"), () => deliver(frm, 1));
			}
			if (frm.doc.purpose === "Regular" && !frm.doc.accounting_period) {
				frm.add_custom_button(__("Create Accounting Period"), () => offer_accounting_period(frm));
			}
		}
	},
});

function run(frm, method) {
	frappe.call({
		method: METHODS + method,
		args: { handover: frm.doc.name },
		freeze: true,
		callback: () => frm.reload_doc(),
	});
}

function deliver(frm, check_only) {
	frappe.call({
		method: METHODS + "deliver",
		args: { handover: frm.doc.name, check_only },
		callback: (response) => frappe.show_alert({ message: response.message, indicator: "blue" }),
	});
}

// The way out beside a refusal of the connector, by its code.
function connector_way_out(row) {
	const ways = {
		unknown_company: __("The connector does not serve this company: allow it in the connector's configuration, then deliver again."),
		folder_not_usable: __("The connector cannot link a file into the folder of this kind (another device or no write access); the sweep tries again, or fix the folder at the connector."),
		name_in_use: __("A file of the same name lies in the watched folder; the sweep tries again once the upload program has taken it."),
		unauthorized: __("The connector does not take the token: set the token of the connector in Kanzleibote Settings again; the sweep tries again."),
		gave_up: __("The sweep stopped after two days; remove the cause, then Deliver to the Connector tries again."),
		no_result: __("Check at the tax office whether the document arrived; the connector names no result."),
		company_not_allowed: __("The connector does not serve this company: allow it in the connector's configuration, then deliver again."),
		describe: __("The connector does not serve this company or kind: set it up there, or choose another route in the Tax Adviser Settings."),
		kind_not_offered: __("The connector offers no folder or address for this kind: set it up there, or choose another route in the Tax Adviser Settings."),
		kind_not_supported_by_store: __("The company's document store takes no package: set its document store version to New and build a new hand-over."),
		unreachable: __("The connector cannot be reached: check its address and token in Kanzleibote Settings; the sweep tries again."),
	};
	if (row.code && ways[row.code]) {
		return ways[row.code];
	}
	if (["Failed", "Not Sent", "Interrupted"].includes(row.state)) {
		return __("Correct the cause named here; Deliver to the Connector then hands the file in again with a new key, and the earlier item stays in its history.");
	}
	if (row.state === "Not Placed") {
		return __("The connector could not place the file; the sweep hands it in again with the same key.");
	}
	if (row.state === "Refused") {
		return __("Correct the cause the connector names, then Deliver to the Connector hands the file in again.");
	}
	return "";
}

function confirm_submit(frm) {
	frappe.confirm(
		__(
			"Submit stores a document id for each voucher with a document image and the files of the hand-over. A submitted hand-over is not changed any more. Submit now?"
		),
		() => run(frm, "submit")
	);
}

function offer_accounting_period(frm) {
	frappe.confirm(
		__(
			"An Accounting Period for {0} to {1} stops new and changed vouchers of the company in this period. Create it?",
			[frappe.datetime.str_to_user(frm.doc.date_from), frappe.datetime.str_to_user(frm.doc.date_to)]
		),
		() =>
			frappe.call({
				method: METHODS + "create_accounting_period",
				args: { handover: frm.doc.name },
				callback: (response) => {
					frappe.show_alert({ message: response.message, indicator: "green" });
					frm.reload_doc();
				},
			})
	);
}

function download(frm, row) {
	const args = { handover: frm.doc.name };
	if (row) {
		args.row = row;
	}
	window.open(`/api/method/${METHODS}download?${new URLSearchParams(args).toString()}`);
}

function render_findings(frm) {
	const field = frm.get_field("findings_html");
	let rows = [];
	try {
		rows = JSON.parse(frm.doc.findings || "[]");
	} catch (error) {
		rows = [];
	}
	if (!rows.length) {
		field.$wrapper.empty();
		return;
	}
	const body = rows
		.map((row) => {
			const level = row.level === "refusal" ? __("Refusal") : __("Warning");
			const indicator = row.level === "refusal" ? "red" : "orange";
			return `<tr>
				<td>${frappe.utils.escape_html(row.voucher || "")}</td>
				<td><span class="indicator-pill ${indicator}">${level}</span></td>
				<td title="${frappe.utils.escape_html(row.detail || row.text)}">${frappe.utils.escape_html(row.text)}</td>
				<td>${row.way_out ? frappe.utils.escape_html(__(row.way_out)) : ""}</td>
			</tr>`;
		})
		.join("");
	field.$wrapper.html(`<table class="table table-bordered table-sm kanzleibote-findings">
		<thead><tr><th>${__("Voucher")}</th><th>${__("Level")}</th><th>${__("What")}</th><th>${__("Way Out")}</th></tr></thead>
		<tbody>${body}</tbody>
	</table>`);
}

function render_files(frm) {
	const field = frm.get_field("files_html");
	if (frm.doc.docstatus !== 1 || !(frm.doc.files || []).length) {
		field.$wrapper.empty();
		return;
	}
	const body = frm.doc.files
		.map(
			(row) => `<tr>
				<td>${frappe.utils.escape_html(row.file_name)}</td>
				<td>${__(row.kind)}</td>
				<td>${__(row.route)}</td>
				<td>${__(row.state)}</td>
				<td class="text-right">${frappe.utils.escape_html(String(row.size || 0))}</td>
				<td>${frappe.utils.escape_html([row.reason, row.code].filter(Boolean).join(" · "))}</td>
				<td>${frappe.utils.escape_html(connector_way_out(row))}</td>
				<td>${row.route === "Download" ? `<button class="btn btn-xs btn-default" data-row="${frappe.utils.escape_html(row.name)}">${__("Download")}</button>` : __(row.route)}</td>
			</tr>`
		)
		.join("");
	field.$wrapper.html(`<table class="table table-bordered table-sm kanzleibote-files">
		<thead><tr><th>${__("File Name")}</th><th>${__("Kind")}</th><th>${__("Route")}</th><th>${__("State")}</th><th class="text-right">${__("Size in Bytes")}</th><th>${__("Reason")}</th><th>${__("Way Out")}</th><th></th></tr></thead>
		<tbody>${body}</tbody>
	</table>`);
	field.$wrapper.find("button[data-row]").on("click", (event) => download(frm, $(event.currentTarget).data("row")));
}
