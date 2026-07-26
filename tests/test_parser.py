from pathlib import Path
import unittest

from src.toastmasters_vpe.parser import parse_members_list, parse_roles


ROOT = Path(__file__).resolve().parents[1]
RAW_DATA = ROOT / "data" / "raw"


class ParserTests(unittest.TestCase):
    def test_parse_roles_returns_entries_without_pandas_or_bs4(self):
        html_path = RAW_DATA / "Toastmasters - easySPEAK Europe - Berliner Redekünstler __ Rollen nach Treffen_0.html"
        rows = parse_roles(html_path.read_text(encoding="utf-8"))

        self.assertTrue(rows)
        self.assertIn("Datum", rows[0])
        self.assertIn("Rolle", rows[0])
        self.assertIn("Mitglied", rows[0])

    def test_parse_members_list_returns_members_without_bs4(self):
        html_path = max((RAW_DATA / "Mitglieder").glob("*.html"))
        members = parse_members_list(str(html_path))

        self.assertTrue(members)
        self.assertTrue(any(member.name == "Anna Lesinska-Adamson" for member in members))
