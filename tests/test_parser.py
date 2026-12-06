from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from src.toastmasters_vpe.parser import (
    is_join_date_export,
    parse_members_list,
    parse_meeting_dates,
    parse_roles,
)


class ParserTests(unittest.TestCase):
    def test_parse_roles_returns_entries_without_pandas_or_bs4(self):
        rows = parse_roles(
            """
            <span class="smalltitle">[Treffen am 01 Sep. 26]</span>
            <table class="forumline">
              <tr><td>Name</td><td>01 Sep. 26</td></tr>
              <tr><td>Redner</td><td><a href="profile?mode=viewprofile&id=1">Test Member</a></td></tr>
            </table>
            """
        )

        self.assertEqual(
            rows,
            [{"Datum": "2026-09-01", "Rolle": "Redner", "Mitglied": "Test Member"}],
        )

    def test_parse_meeting_dates_keeps_empty_role_columns(self):
        dates = parse_meeting_dates(
            """
            <table class="forumline">
              <tr><td>Name</td><td>01 Sep. 26</td><td>15 Sep. 26</td></tr>
              <tr><td>Redner</td><td></td><td></td></tr>
            </table>
            """
        )

        self.assertEqual(
            dates,
            [date(2026, 9, 1), date(2026, 9, 15)],
        )

    def test_parse_members_list_returns_members_without_bs4(self):
        members = self._parse_members(
            '<a href="profile?mode=viewprofile&id=1">Test Member</a>'
            '<span id="email_status_1">Active</span>'
        )

        self.assertEqual(len(members), 1)
        self.assertEqual(members[0].name, "Test Member")
        self.assertTrue(members[0].is_active)

    def test_parse_members_list_extracts_join_date(self):
        html = (
            '<div id="email_l_column_s">Anmeldedatum</div>'
            '<a href="profile?mode=viewprofile&id=1">Test Member</a>'
            '<span id="email_status_1">Active</span>'
            '<td id="column_s_1"><span>14 Nov. 17</span></td>'
        )
        members = self._parse_members(html)

        self.assertEqual(str(members[0].join_date), "2017-11-14")
        self.assertTrue(self._is_join_date_export(html))

    def test_parse_members_list_ignores_other_date_columns(self):
        members = self._parse_members(
            '<div id="email_l_column_s">Zuletzt angemeldet am</div>'
            '<a href="profile?mode=viewprofile&id=1">Test Member</a>'
            '<span id="email_status_1">Active</span>'
            '<td id="column_s_1"><span>14 Nov. 17</span></td>'
        )

        self.assertIsNone(members[0].join_date)

    @staticmethod
    def _is_join_date_export(html: str):
        with TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "members.html"
            path.write_text(html, encoding="utf-8")
            return is_join_date_export(str(path))

    @staticmethod
    def _parse_members(html: str):
        with TemporaryDirectory() as tmpdir:
            path = Path(tmpdir) / "members.html"
            path.write_text(html, encoding="utf-8")
            return parse_members_list(str(path))
