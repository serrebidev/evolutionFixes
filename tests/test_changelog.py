"""The manifest changelog must match the CHANGELOG.md section for its version.

The Add-on Store shows the manifest changelog as the version's What's new.
The release workflow zips addon/ as shipped and runs the tests before
building, so a missing or stale manifest changelog fails the release
instead of shipping the wrong What's new.
"""

import pathlib
import re
import unittest

_root = pathlib.Path(__file__).parents[1]


class ChangelogTest(unittest.TestCase):
	def test_manifest_changelog_matches_changelog_md(self):
		manifest = (_root / "addon/manifest.ini").read_text(encoding="utf-8")
		version = re.search(r"^version = (.+)$", manifest, re.MULTILINE).group(1).strip()
		match = re.search(r'^changelog = """(.*?)"""', manifest, re.MULTILINE | re.DOTALL)
		self.assertIsNotNone(match, "addon/manifest.ini has no changelog field")
		notes = (_root / "CHANGELOG.md").read_text(encoding="utf-8")
		section = re.search(
			rf"^## {re.escape(version)}\n(.*?)(?=^## |\Z)",
			notes,
			re.MULTILINE | re.DOTALL,
		)
		self.assertIsNotNone(section, f"CHANGELOG.md has no '## {version}' section")
		self.assertEqual(match.group(1).strip(), section.group(1).strip())


if __name__ == "__main__":
	unittest.main()
