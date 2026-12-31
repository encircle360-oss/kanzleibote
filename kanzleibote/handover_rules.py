"""The rules of a hand-over record that need no site, without Frappe: its name, the fingerprint that tells whether
its build is still current, the routes of its files, and the releases a person entered on it.

A hand-over is named after its company and its period, never after the day it was made: `<abbr>-<period>` for the
regular one, `<abbr>-<period>-C<n>` for corrections and `<abbr>-<period>-T<n>` for tests. A regular hand-over that is
made again after a cancelled one gets the next free suffix `-2`, `-3`; an amended one gets Frappe's own."""

import copy
import hashlib
import json
import re
from collections.abc import Iterable, Mapping

from kanzleibote import messages, registry
from kanzleibote.findings import OPENING_ENTRY, SETTLED_CANCELLATION, WITHOUT_IMAGE

DOWNLOAD = "Download"
CONNECTOR = "Connector"
ELSEWHERE = "Delivered Elsewhere"
BATCH = "Batch"
LATE_BATCH = re.compile(r"EXTF_Buchungsstapel_[0-9-]+-(Storno|Nachtrag)\.csv")
PACKAGE = "Package"
PLAIN_DOCUMENT = "Plain Document"
# The routes of the documents of each kind of voucher in the settings, by the kind of the input format.
KIND_ROUTE_FIELDS = {
	"outgoing_invoice": "route_outgoing_invoices",
	"incoming_invoice": "route_incoming_invoices",
	"other": "route_other_documents",
}
ROUTE_FIELDS = {BATCH: "route_batch", PACKAGE: "route_package"}
SUFFIXES = {registry.CORRECTION: "C", registry.TEST: "T"}


def name(abbr: str, period: str, purpose: str, taken: Iterable[str]) -> str:
	"""The name of a new hand-over; taken holds the names that exist already."""
	taken = set(taken)
	base = f"{abbr}-{period}"
	if purpose in SUFFIXES:
		number = 1
		while f"{base}-{SUFFIXES[purpose]}{number}" in taken:
			number += 1
		return f"{base}-{SUFFIXES[purpose]}{number}"
	if base not in taken:
		return base
	number = 2
	while f"{base}-{number}" in taken:
		number += 1
	return f"{base}-{number}"


def fingerprint(
	entries: Iterable[str],
	vouchers: Iterable[tuple[str, str, int]],
	files: Iterable[str],
	settings_modified: str,
	releases: Mapping[str, tuple[str, str]],
) -> str:
	"""What a build read, in one SHA-256: the ledger entries of the period, the state of their vouchers, the files
	attached to them, when the settings changed last and the releases. A voucher booked, cancelled or given a file
	since the build, or a release changed, changes it."""
	data = {
		"entries": sorted(entries),
		"vouchers": sorted([list(voucher) for voucher in vouchers]),
		"files": sorted(files),
		"settings": settings_modified,
		"releases": sorted([voucher, *release] for voucher, release in releases.items()),
	}
	return hashlib.sha256(json.dumps(data, sort_keys=True).encode("utf-8")).hexdigest()


def releases(rows: Iterable[Mapping]) -> tuple[dict[str, str], list[str]]:
	"""The reasons of the vouchers released without an image, by voucher, and the cancelled vouchers settled outside
	the hand-over, from the rows of a hand-over that carry a reason."""
	without_image: dict[str, str] = {}
	settled: list[str] = []
	for row in rows:
		reason = " ".join((row.get("release_reason") or "").split())
		if not reason:
			continue
		voucher = registry.ref(row["voucher_type"], row["voucher_no"])
		if row.get("release_kind") == WITHOUT_IMAGE:
			without_image[voucher] = reason
		elif row.get("release_kind") in (SETTLED_CANCELLATION, OPENING_ENTRY):
			settled.append(voucher)
	return without_image, settled


def delivered_elsewhere(data: Mapping, routes: Mapping[str, str]) -> dict:
	"""The input with the documents of each kind of voucher that another system delivers taken out, each voucher
	released with that reason, so that no id is issued for them and their rows carry no link."""
	result = copy.deepcopy(dict(data))
	for voucher in result.get("vouchers", []):
		if routes.get(KIND_ROUTE_FIELDS[voucher["kind"]]) != ELSEWHERE:
			continue
		voucher.pop("file", None)
		voucher.pop("attachments", None)
		voucher["document_missing_reason"] = messages.DELIVERED_ELSEWHERE
	return result


def file_kind(file_name: str, batch_name: str) -> str:
	"""The kind of a file of a hand-over: its batch, a batch of late reversals for an earlier period, a package
	part or a plain document."""
	if file_name == batch_name or LATE_BATCH.fullmatch(file_name):
		return BATCH
	if file_name.startswith("package-") and file_name.endswith(".zip"):
		return PACKAGE
	return PLAIN_DOCUMENT


def route(kind: str, voucher_kind: str, routes: Mapping[str, str]) -> str:
	"""The route of a file: the batch and the package by their own setting, a plain document by the kind of its
	voucher."""
	if kind in ROUTE_FIELDS:
		return routes.get(ROUTE_FIELDS[kind]) or DOWNLOAD
	return routes.get(KIND_ROUTE_FIELDS.get(voucher_kind, "route_other_documents")) or DOWNLOAD
