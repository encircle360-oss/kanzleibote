"""What a person sees of a hand-over on the desk, in English and in German: the settings of the company, a refused
build with its findings as a table and the row to release the invoice without image, a built draft that offers
Submit, a submitted hand-over with its downloads, and the registry of document ids. Each test leaves its picture for
the user guide in <output>/pictures/<language>."""

from urllib.parse import quote

# The locale of each language, as conftest.py gives it to the pages of the desk.
LOCALES = {"en": "en-GB", "de": "de-DE"}
SLUGS = {
	"Handover": "handover",
	"Tax Adviser Settings": "tax-adviser-settings",
	"Document Store ID": "document-store-id",
}
TEXTS = {
	"en": {
		"way_out": "Way Out",
		"submit": "Submit",
		"download": "Download",
		"release": "Reason for the Release",
	},
	"de": {
		"way_out": "Ausweg",
		"submit": "Buchen",
		"download": "Herunterladen",
		"release": "Grund der Freigabe",
	},
}


def open_form(page, doctype: str, name: str) -> None:
	page.goto(f"/desk/{SLUGS[doctype]}/{quote(name)}", wait_until="domcontentloaded")
	page.wait_for_function("(name) => window.cur_frm && cur_frm.doc && cur_frm.doc.name === name", arg=name)
	page.wait_for_timeout(500)


def picture(page, output, language: str, name: str) -> None:
	folder = output / "pictures" / language
	folder.mkdir(parents=True, exist_ok=True)
	# The desk scrolls inside its own frame, so the picture takes a window tall enough for the whole form.
	height = page.evaluate(
		"""() => Math.max(900, ...[...document.querySelectorAll('body, html, .main-section, .page-container, .layout-main-section')]
			.map((element) => element.scrollHeight + element.getBoundingClientRect().top + 80))"""
	)
	page.set_viewport_size({"width": 1440, "height": min(height, 2400)})
	page.wait_for_timeout(500)
	page.screenshot(path=folder / f"{name}.png", full_page=True)


def test_the_built_states_the_pictures_need(documents, language):
	assert documents["states"][documents["refused"]] == ["Refused", 0]
	assert documents["states"][documents["built"]] == ["Built", 0]
	assert documents["states"][documents["submitted"]] == ["Built", 1]


def test_the_settings_of_the_company(page, documents, output, language):
	open_form(page, "Tax Adviser Settings", documents["company"])
	adviser = page.locator(".frappe-control[data-fieldname='adviser_number'] input")
	adviser.wait_for()
	assert adviser.input_value() == "1001"
	page.locator(".frappe-control[data-fieldname='tax_accounts'] .tb-selected-value").first.wait_for()
	picture(page, output, language, "settings")


def test_a_refused_build_shows_its_findings_and_the_row_to_release(page, documents, output, language):
	open_form(page, "Handover", documents["refused"])
	table = page.locator(".kanzleibote-findings")
	table.wait_for()
	assert table.get_by_text(TEXTS[language]["way_out"]).count() == 1
	assert table.locator("tbody tr").count() >= 1
	assert page.evaluate("() => cur_frm.doc.vouchers.length") == 1
	assert page.evaluate("() => cur_frm.doc.vouchers[0].release_kind") == "Without Image"
	picture(page, output, language, "handover-refused")


def test_a_built_draft_offers_submit(page, documents, output, language):
	open_form(page, "Handover", documents["built"])
	page.locator(".page-actions .primary-action").get_by_text(
		TEXTS[language]["submit"], exact=True
	).first.wait_for()
	picture(page, output, language, "handover-built")


def test_a_submitted_hand_over_offers_its_downloads(page, documents, output, language):
	open_form(page, "Handover", documents["submitted"])
	files = page.locator(".kanzleibote-files")
	files.wait_for()
	assert files.get_by_role("button", name=TEXTS[language]["download"]).count() >= 2
	picture(page, output, language, "handover-submitted")


def test_the_registry_of_document_ids(page, documents, output, language):
	page.goto(f"/desk/document-store-id?company={quote(documents['company'])}", wait_until="domcontentloaded")
	page.locator(".list-row-container").first.wait_for()
	picture(page, output, language, "document-ids")


def test_the_voucher_shows_its_id_on_its_connections(page, documents, output, language):
	page.goto(f"/desk/purchase-invoice/{quote(documents['purchase'])}", wait_until="domcontentloaded")
	page.wait_for_function("(name) => window.cur_frm && cur_frm.doc.name === name", arg=documents["purchase"])
	page.locator(".form-dashboard [data-doctype='Document Store ID']").first.wait_for(state="attached")


def test_the_page_of_the_tax_office(browser, base_url, documents, output, language):
	"""A website user of the tax office, signed in with the password that e2e_data.py set, on /tax-office."""
	user, password = documents["tax_office"][language]
	context = browser.new_context(
		base_url=base_url, viewport={"width": 1280, "height": 900}, locale=LOCALES[language]
	)
	try:
		page = context.new_page()
		login = page.request.post("/api/method/login", form={"usr": user, "pwd": password})
		assert login.ok, login.text()
		page.goto("/tax-office", wait_until="domcontentloaded")
		section = page.locator(f"section[data-company='{documents['company']}']")
		section.wait_for()
		assert section.get_by_role("link", name=TEXTS[language]["download"]).count() >= 2
		picture(page, output, language, "tax-office")
	finally:
		context.close()
