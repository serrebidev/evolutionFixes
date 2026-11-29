import importlib.util
import pathlib
import unittest

_path = pathlib.Path(__file__).parents[1] / "addon/globalPlugins/evolutionFixes/rows.py"
_spec = importlib.util.spec_from_file_location("rows", _path)
rows = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(rows)


class RowTextTest(unittest.TestCase):
	def test_unread_first_and_name_without_address(self):
		self.assertEqual(
			rows.rowText({
				"Status": "Unseen",
				"From": "Google <no-reply@accounts.google.com>",
				"Subject": "Security alert",
				"Date": "Today 11:02",
			}),
			"unread, Google, Security alert, Today 11:02",
		)

	def test_read_message_has_no_status(self):
		self.assertEqual(rows.rowText({"Status": "Seen", "From": "A <a@x>", "Subject": "Hi", "Date": "D"}), "A, Hi, D")

	def test_quoted_name_and_bare_address(self):
		self.assertEqual(rows._displayName('"Arkle Plex" <plex@arkle.us>'), "Arkle Plex")
		self.assertEqual(rows._displayName("bob@x.com"), "bob@x.com")

	def test_empty_columns_skipped(self):
		self.assertEqual(rows.rowText({"From": "bob@x.com", "Subject": "", "Date": "D"}), "bob@x.com, D")


if __name__ == "__main__":
	unittest.main()
