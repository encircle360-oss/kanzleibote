"""Decides from the output of `osslsigncode verify` whether desktop-setup may run an installer.

Usage: osslsigncode verify -in FILE | check-signature.py MODE SIGNER STATUS

MODE chain:  osslsigncode's exit STATUS must be 0, every signature must verify against the system's CA
             certificates, and no signature may fail.
MODE digest: for publishers whose code-signing roots are not in public trust stores; every signature's signed
             digest must match the file. The pinned hash that desktop-setup checks as well is then mandatory.
In both modes, the file must carry at least one signature, and the leaf signer of every signature must carry the
subject component SIGNER, such as "CN=Example eG" (exactly, not as part of a longer value).
The chain check needs the certificate authorities' revocation lists, which osslsigncode fetches over HTTP; when it
could not fetch one, the first problem named says so.
"""

import re
import sys

SIGNER_SECTION = re.compile(r"^Signer's certificate:", re.M)
SUBJECT = re.compile(r"^\s*Subject:\s*(.+?)\s*$", re.M)
CURRENT = re.compile(r"^Current message digest\s*:\s*(\S+)", re.M)
CALCULATED = re.compile(r"^Calculated message digest\s*:\s*(\S+)", re.M)
# osslsigncode's words when it could not fetch a certificate authority's revocation list (the second spelling is its own).
REVOCATION_LIST_UNREACHABLE = re.compile(r"Failed to get data|Faild to get CRL")


def signers(output: str) -> list[str]:
	"""The leaf signer's subject of each signature: the first subject after each signer section."""
	subjects = []
	for section in SIGNER_SECTION.split(output)[1:]:
		match = SUBJECT.search(section)
		subjects.append(match[1] if match else "")
	return subjects


def carries(subject: str, component: str) -> bool:
	"""Whether the subject, printed as "/C=../CN=.." or as "CN=..,C=..", has exactly this component."""
	parts = re.split(r"\s*[,/]\s*", subject.strip())
	return component.strip() in parts


def problems(output: str, mode: str, component: str, status: int) -> list[str]:
	found = []
	if mode == "chain" and REVOCATION_LIST_UNREACHABLE.search(output):
		found.append("the revocation list could not be fetched: check firewall or proxy for HTTP (port 80)")
	subjects = signers(output)
	if not subjects:
		found.append("the file carries no signature")
	for subject in subjects:
		if not carries(subject, component):
			found.append(f"a signature is by '{subject}', expected {component}")
	if mode == "chain":
		if status != 0:
			found.append(f"osslsigncode exited with {status}")
		if "Signature verification: ok" not in output:
			found.append("no signature verified")
		if re.search(r"verification:\s*failed", output, re.I):
			found.append("a verification failed")
	elif mode == "digest":
		current, calculated = CURRENT.findall(output), CALCULATED.findall(output)
		if not current or len(current) != len(calculated) or current != calculated:
			found.append("a signed digest does not match the file")
	else:
		found.append(f"unknown mode {mode}")
	return found


def main(argv: list[str]) -> int:
	mode, component, status = argv[1], argv[2], int(argv[3])
	output = sys.stdin.read()
	found = problems(output, mode, component, status)
	for problem in found:
		sys.stderr.write(f"check-signature: {problem}\n")
	if not found:
		sys.stdout.write(f"check-signature: signed by {'; '.join(signers(output))}\n")
	return 1 if found else 0


if __name__ == "__main__":
	sys.exit(main(sys.argv))
