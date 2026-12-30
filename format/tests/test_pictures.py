"""The pictures of the guide are what format/scripts/make_pictures.py makes from the invented examples today, so that a
change of the command line's output shows up here until the pictures are made again. Outside the repository, where
the documentation is not beside the package, the test is skipped."""

import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
PICTURES = ROOT.parent / "docs" / "bilder"
RENDERER = ROOT.parent / "scripts" / "render_terminal.py"


@pytest.mark.skipif(
	not RENDERER.is_file(), reason="the repository's renderer and documentation are not beside the package"
)
def test_the_pictures_of_the_guide_are_current(tmp_path):
	sys.path.insert(0, str(ROOT / "scripts"))
	try:
		import make_pictures
	finally:
		sys.path.pop(0)
	made = make_pictures.make(tmp_path)
	assert [path.name for path in made] == [
		"format-check.svg",
		"format-build.svg",
		"format-build-new-store.svg",
		"format-plain.svg",
		"format-refused.svg",
	]
	for path in made:
		assert path.read_bytes() == (PICTURES / path.name).read_bytes(), (
			f"{path.name} is out of date: run python format/scripts/make_pictures.py"
		)
