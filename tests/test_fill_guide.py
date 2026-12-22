"""The guide's three owner-only values: blanks stop a release build, ALLOW_BLANKS=1 allows a rehearsal."""
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
import fill_guide  # noqa: E402

TEXT = "call {{HELP}} / from {{GAVE}} / photo {{PHOTO}}"
FULL = {"help": "Ann 555-0100", "gave": "Bob", "photo": "Cy & Di"}


class FillGuideTests(unittest.TestCase):
    def test_all_filled(self):
        out, blanks = fill_guide.fill(TEXT, FULL, False)
        self.assertEqual(out, "call Ann 555-0100 / from Bob / photo Cy &amp; Di")
        self.assertEqual(blanks, [])

    def test_blank_marker_refuses_release(self):
        with self.assertRaises(SystemExit):
            fill_guide.fill(TEXT, {**FULL, "gave": "____"}, False)

    def test_missing_key_refuses_release(self):
        with self.assertRaises(SystemExit):
            fill_guide.fill(TEXT, {"help": "x", "gave": "y"}, False)

    def test_allow_blanks_keeps_a_line_to_write_on(self):
        out, blanks = fill_guide.fill(TEXT, {**FULL, "photo": "____"}, True)
        self.assertEqual(blanks, ["photo"])
        self.assertIn("photo ____________________", out)

    def test_repo_values_file_has_three_lines_and_template_has_all_markers(self):
        root = Path(__file__).resolve().parents[1]
        vals = fill_guide.read_values(root / "docs" / "guide_values.txt")
        self.assertEqual(sorted(vals), ["gave", "help", "photo"])
        html = (root / "docs" / "INSTALL_ON_MAC.html").read_text()
        for k in ("{{HELP}}", "{{GAVE}}", "{{PHOTO}}"):
            self.assertIn(k, html)


if __name__ == "__main__":
    unittest.main()
