from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from src.toastmasters_vpe.parser import (
    discover_role_history_exports,
    is_join_date_export,
    parse_members_list,
    parse_meeting_dates,
    parse_roles,
)
from src.toastmasters_vpe.identity import (
    consolidate_members,
    extract_easy_speak_id,
    member_identity_key,
    normalize_member_name,
)
from src.toastmasters_vpe.models import Member, RoleEntry


class ParserTests(unittest.TestCase):
    def test_discovers_role_exports_recursively_and_deduplicates_resolved_paths(self):
        with TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            direct = root / "Rollen nach Treffen direct.html"
            nested = root / "Mitglieder" / "archive" / "Rollen nach Treffen nested.html"
            unrelated = root / "Mitglieder" / "archive" / "members.html"
            direct.write_text("", encoding="utf-8")
            nested.parent.mkdir(parents=True)
            nested.write_text("", encoding="utf-8")
            unrelated.write_text("", encoding="utf-8")
            link = root / "Rollen nach Treffen link.html"
            link.symlink_to(direct)

            discovered = discover_role_history_exports(root)

            self.assertEqual(
                discovered,
                sorted({direct.resolve(), nested.resolve()}, key=str),
            )

    def test_normalize_member_name_removes_easy_speak_formatting(self):
        variants = [
            "Anna Example",
            "2 Anna Example",
            "Anna Example ✓",
            " Anna\u00a0 Example ",
            "ANNA EXAMPLE",
        ]

        self.assertEqual(
            {member_identity_key(value) for value in variants},
            {"anna example"},
        )
        self.assertEqual(normalize_member_name("Märie-José O'Neil"), "Märie-José O'Neil")

    def test_extract_easy_speak_id_from_profile_link(self):
        self.assertEqual(
            extract_easy_speak_id("profile?mode=viewprofile&amp;u=42"),
            "42",
        )

    def test_consolidate_members_uses_stable_id_and_merges_join_dates(self):
        members, diagnostics = consolidate_members(
            [
                Member("2 Anna Example", join_date=date(2026, 2, 1), easy_speak_id="42"),
                Member("Anna Example ✓", join_date=date(2026, 1, 1), easy_speak_id="42"),
                Member("Other Person", easy_speak_id="99"),
            ]
        )

        self.assertEqual(len(members), 2)
        anna = next(member for member in members if member.easy_speak_id == "42")
        self.assertEqual(anna.name, "Anna Example")
        self.assertEqual(anna.join_date, date(2026, 1, 1))
        self.assertEqual(diagnostics.records_processed, 3)
        self.assertEqual(diagnostics.unique_identities, 2)
        self.assertEqual(diagnostics.duplicate_records_consolidated, 1)

    def test_consolidate_members_reports_conflicting_ids_without_merging(self):
        members, diagnostics = consolidate_members(
            [
                Member("Anna Example", easy_speak_id="42"),
                Member("Anna Example ✓", easy_speak_id="99"),
            ]
        )

        self.assertEqual(len(members), 2)
        self.assertEqual(diagnostics.unresolved_identity_conflicts, 1)

    def test_role_entry_identity_uses_stable_id(self):
        first = RoleEntry("2026-01-01", "Speaker", "speaker", "2 Anna Example", "42")
        second = RoleEntry("2026-01-01", "Speaker", "speaker", "Anna Example ✓", "42")

        self.assertEqual(first.member_id, second.member_id)
        self.assertEqual(first.id, second.id)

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

    def test_parse_roles_can_include_stable_profile_ids(self):
        rows = parse_roles(
            """
            <table class="forumline">
              <tr><td>Name</td><td>01 Sep. 26</td></tr>
              <tr><td>Redner</td><td><a href="profile?mode=viewprofile&amp;u=42">2 Test Member ✓</a></td></tr>
            </table>
            """,
            include_member_ids=True,
        )

        self.assertEqual(
            rows,
            [{
                "Datum": "2026-09-01",
                "Rolle": "Redner",
                "Mitglied": "Test Member",
                "MitgliedID": "42",
            }],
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
