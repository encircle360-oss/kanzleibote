"""The command `bench kanzleibote-fetch-schema`: fetches the vendor's schema of document.xml into the folder the app
checks against, kanzleibote-xsd in the bench's sites folder (or $KANZLEIBOTE_XSD_DIR). The schema is never part of
the repository or of an image; a server fetches it once, and installing or migrating the app tries the same."""

import os
import sys

import click
from kanzleibote_format import schema

SCHEMA_FOLDER = "kanzleibote-xsd"


def folder() -> str:
	"""bench runs its commands in the sites folder."""
	return os.environ.get(schema.DIRECTORY_ENV) or os.path.abspath(SCHEMA_FOLDER)


@click.command("kanzleibote-fetch-schema")
def fetch_schema():
	"""Fetch the vendor's schema of document.xml for the check of every hand-over."""
	try:
		written = schema.fetch(target=folder())
	except schema.SchemaUnavailable as error:
		click.echo(f"The vendor's schema could not be fetched: {error}", err=True)
		sys.exit(1)
	for path in written:
		click.echo(path)


commands = [fetch_schema]
