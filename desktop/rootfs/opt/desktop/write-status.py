"""Writes what the connector may know about the desktop into the status volume.

The connector never mounts the Wine prefix, where the user's sign-in to the upload program is stored (user.reg).
This writer reads only the number and the write times of the credential entries there, never a value, and
publishes them every 30 seconds as status/session.json, readable for the desktop's group, in which the
connector runs under its own user id. It also copies the program's logs to
status/log (final and state logs of the last three days), from which the connector tells whether a file was
taken or refused.

Usage: write-status.py <wine prefix> <status folder>; APP_LOG_DIRECTORY is the program's log folder relative to
C:\\ in the prefix.
"""

import datetime
import json
import os
import re
import sys
import time

SECTION = re.compile(r"^\[Software\\\\Wine\\\\Credential Manager\\\\[^\]]+\]")
TIME = re.compile(r"^#time=([0-9a-f]+)$")
FILETIME_ORIGIN = datetime.datetime(1601, 1, 1, tzinfo=datetime.UTC)
INTERVAL_SECONDS = 30
# The program writes three logs per day, final<yyyymmdd>.log with the results, state<yyyymmdd>.log and
# details<yyyymmdd>.log; the connector needs the first two.
DAILY_LOG = re.compile(r"^(final|state)(\d{8})\.log$")
DAYS_KEPT = 3


def credential_times(user_reg):
	"""One entry per credential section of user.reg: its write time, or None when the section names none."""
	times, in_section = [], False
	try:
		with open(user_reg, encoding="latin-1") as handle:
			for raw in handle:
				line = raw.rstrip("\n")
				if line.startswith("["):
					in_section = bool(SECTION.match(line))
					if in_section:
						times.append(None)
					continue
				match = TIME.match(line) if in_section else None
				if match and times:
					times[-1] = FILETIME_ORIGIN + datetime.timedelta(
						microseconds=int(match.group(1), 16) // 10
					)
	except OSError:
		return []
	return times


def iso(value):
	return value.strftime("%Y-%m-%dT%H:%M:%SZ") if value else None


def session(user_reg):
	times = credential_times(user_reg)
	written = [moment for moment in times if moment]
	return {
		"credentialEntries": len(times),
		"credentialWrittenAt": iso(max(written)) if written else None,
		"updatedAt": iso(datetime.datetime.now(datetime.UTC)),
	}


def write(path, content):
	temporary = f"{path}.tmp"
	with open(temporary, "w", encoding="utf-8") as handle:
		json.dump(content, handle, indent=2)
	os.chmod(temporary, 0o640)
	os.replace(temporary, path)


def copy_log(source, copy):
	"""Copies source up to its last complete line, readable for the group, with the write time it had when read.

	The source is looked at before it is read, so that a line appended meanwhile leaves the copy with an older write
	time or a smaller size than the source, and a later cycle copies again; a line still being written stays out.
	"""
	try:
		read = os.stat(source)
	except OSError:
		return
	try:
		current = os.stat(copy)
		if current.st_mtime_ns == read.st_mtime_ns and current.st_size == read.st_size:
			return
	except OSError:
		pass
	with open(source, "rb") as handle:
		data = handle.read(read.st_size)
	data = data[: data.rfind(b"\n") + 1]
	temporary = f"{copy}.tmp"
	descriptor = os.open(temporary, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o640)
	with os.fdopen(descriptor, "wb") as handle:
		os.fchmod(handle.fileno(), 0o640)
		handle.write(data)
	os.utime(temporary, ns=(read.st_atime_ns, read.st_mtime_ns))
	os.replace(temporary, copy)


def copy_logs(source, target):
	"""Mirrors the final and state logs of the program's last three days from source into target, readable for the
	connector."""
	os.makedirs(target, exist_ok=True)
	# The connector reads the status through the desktop's group.
	os.chmod(target, 0o2750)  # noqa: S103
	try:
		daily = [(entry, DAILY_LOG.match(entry.name)) for entry in os.scandir(source) if entry.is_file()]
	except OSError:
		daily = []
	daily = [(entry, match[2]) for entry, match in daily if match]
	days = sorted({day for _, day in daily}, reverse=True)[:DAYS_KEPT]
	logs = [entry for entry, day in daily if day in days]
	keep = {entry.name for entry in logs}
	for entry in logs:
		copy_log(entry.path, os.path.join(target, entry.name))
	for name in os.listdir(target):
		if name not in keep:
			os.remove(os.path.join(target, name))


def main():
	prefix, status = sys.argv[1], sys.argv[2]
	log_source = os.path.join(prefix, "drive_c", os.environ.get("APP_LOG_DIRECTORY", ""))
	while True:
		write(os.path.join(status, "session.json"), session(os.path.join(prefix, "user.reg")))
		copy_logs(log_source, os.path.join(status, "log"))
		time.sleep(INTERVAL_SECONDS)


if __name__ == "__main__":
	main()
