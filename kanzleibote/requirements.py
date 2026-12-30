"""The Frappe and ERPNext versions Kanzleibote needs, without Frappe. 16.52.0 is the first Frappe release with
`remove_sidebar_rows` of the Dock, which removing the app calls to take its entry off the rail (install.py); what the
read side uses of ERPNext (GL Entry with is_cancelled, the four voucher DocTypes, Fiscal Year, File) is older than
ERPNext 16, so the minimum of ERPNext is the release of the same number, which itself requires Frappe 16.50.0 or
later."""

import re

MINIMUM_FRAPPE = "16.52.0"
MINIMUM_ERPNEXT = "16.52.0"
TOO_OLD = "Kanzleibote needs ERPNext {0} or later; this site has ERPNext {1}. Update ERPNext first."
FRAPPE_TOO_OLD = "Kanzleibote needs Frappe {0} or later; this site has Frappe {1}. Update Frappe first."

OLD = "old"
UNREADABLE = "unreadable"
UNREADABLE_TEXT = (
	"Kanzleibote could not read the version of {0} on this site ({1}); it needs {0} {2} or later. Install a released "
	"version, or one whose version names its numbers."
)


def problem(version: str, minimum: str = MINIMUM_ERPNEXT) -> str | None:
	"""OLD where a version is older than the minimum, UNREADABLE where it names no number, else None. The leading
	digits of each part count (16.52.0rc1, 16.52.0.dev0 and v16.52.0 are 16.52.0); a development form such as
	16.x.x-develop counts as new enough only where its leading number reaches the minimum's major version."""
	wanted = tuple(int(part) for part in minimum.split("."))
	numbers: list[int] = []
	for part in version.strip().lstrip("vV").split("-")[0].split("."):
		digits = re.match(r"\d+", part)
		if not digits:
			if not numbers:
				return UNREADABLE
			if part.lower() == "x":
				return None if numbers[0] >= wanted[0] else OLD
			break
		numbers.append(int(digits.group()))
	return OLD if tuple(numbers) < wanted else None


TEXTS = (TOO_OLD, FRAPPE_TOO_OLD, UNREADABLE_TEXT)
