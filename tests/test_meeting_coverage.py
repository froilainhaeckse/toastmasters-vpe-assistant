from datetime import date, timedelta
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from src.toastmasters_vpe.meeting_coverage import (
    ClubConfigError,
    analyze_coverage,
    calculate_expected_meetings,
    limit_to_historical_range,
    load_club_config,
    load_role_history_exports,
    source_coverage_dates,
)
from src.toastmasters_vpe.models import RoleEntry


CONFIG = """
schedule_start: "2026-01-01"
meeting_schedule:
  - valid_from: null
    valid_until: "2026-02-28"
    weekday: tuesday
    occurrences: [2, 4]
  - valid_from: "2026-03-01"
    valid_until: null
    weekday: tuesday
    occurrences: [1, 3]
    optional_occurrences: [5]
meeting_exceptions:
  cancelled: ["2026-04-07"]
  additional: ["2026-03-10"]
"""


class MeetingCoverageTests(unittest.TestCase):
    def setUp(self):
        self.tempdir = TemporaryDirectory()
        self.config_path = Path(self.tempdir.name) / "club.yaml"
        self.config_path.write_text(CONFIG, encoding="utf-8")
        self.config = load_club_config(self.config_path)

    def tearDown(self):
        self.tempdir.cleanup()

    def test_calculates_second_and_fourth_tuesdays(self):
        regular, optional = calculate_expected_meetings(
            date(2026, 2, 1),
            date(2026, 2, 28),
            self.config,
        )

        self.assertEqual(regular, {date(2026, 2, 10), date(2026, 2, 24)})
        self.assertEqual(optional, set())

    def test_calculates_first_and_third_tuesdays_after_schedule_change(self):
        regular, optional = calculate_expected_meetings(
            date(2026, 3, 1),
            date(2026, 3, 31),
            self.config,
        )

        self.assertEqual(regular, {date(2026, 3, 3), date(2026, 3, 17)})
        self.assertEqual(optional, {date(2026, 3, 31)})

    def test_fifth_tuesday_is_optional_and_missing_fifth_is_empty(self):
        june_regular, june_optional = calculate_expected_meetings(
            date(2026, 6, 1),
            date(2026, 6, 30),
            self.config,
        )
        april_regular, april_optional = calculate_expected_meetings(
            date(2026, 4, 1),
            date(2026, 4, 30),
            self.config,
        )

        self.assertIn(date(2026, 6, 30), june_optional)
        self.assertNotIn(date(2026, 6, 30), june_regular)
        self.assertNotIn(date(2026, 4, 28), april_optional)
        self.assertEqual(april_regular, {date(2026, 4, 7), date(2026, 4, 21)})

    def test_schedule_transition_is_boundary_aware(self):
        regular, _ = calculate_expected_meetings(
            date(2026, 2, 24),
            date(2026, 3, 3),
            self.config,
        )

        self.assertEqual(regular, {date(2026, 2, 24), date(2026, 3, 3)})

    def test_coverage_distinguishes_missing_source_and_source_without_roles(self):
        entries = [
            RoleEntry(
                date="2026-03-03",
                role="Timer",
                role_key="timer",
                member_name="Synthetic Member",
            ),
            RoleEntry(
                date="2026-03-03",
                role="Timer",
                role_key="timer",
                member_name="Synthetic Member",
            ),
        ]
        report = analyze_coverage(
            date(2026, 3, 1),
            date(2026, 3, 31),
            self.config,
            source_meeting_dates={
                date(2026, 3, 3),
                date(2026, 3, 17),
                date(2026, 3, 31),
                date(2026, 3, 10),
            },
            role_entries=entries,
        )

        self.assertEqual(report.documented_regular_dates, (date(2026, 3, 3),))
        self.assertEqual(report.source_without_roles_dates, (date(2026, 3, 17),))
        self.assertEqual(report.absent_from_source_dates, ())
        self.assertEqual(report.optional_dates, (date(2026, 3, 31),))
        self.assertEqual(report.additional_dates, (date(2026, 3, 10),))
        status_by_date = {
            meeting.meeting_date: meeting.status for meeting in report.meetings
        }
        self.assertEqual(
            status_by_date[date(2026, 3, 17)],
            "Source present, no roles",
        )
        self.assertEqual(report.coverage_percentage, 50.0)

    def test_coverage_reports_cancelled_meetings_and_excludes_them_from_denominator(self):
        report = analyze_coverage(
            date(2026, 4, 1),
            date(2026, 4, 30),
            self.config,
            source_meeting_dates={date(2026, 4, 21)},
            role_entries=[
                RoleEntry(
                    date="2026-04-21",
                    role="Timer",
                    role_key="timer",
                    member_name="Synthetic Member",
                )
            ],
        )

        self.assertEqual(report.cancelled_dates, (date(2026, 4, 7),))
        self.assertEqual(report.documented_regular_dates, (date(2026, 4, 21),))
        self.assertEqual(report.missing_role_data_dates, ())
        self.assertEqual(report.coverage_percentage, 100.0)

    def test_empty_input_is_reported_as_missing_regular_data(self):
        report = analyze_coverage(
            date(2026, 3, 1),
            date(2026, 3, 31),
            self.config,
        )

        self.assertEqual(
            report.missing_role_data_dates,
            (date(2026, 3, 3), date(2026, 3, 17)),
        )
        self.assertEqual(report.optional_dates, (date(2026, 3, 31),))

    def test_historical_source_range_excludes_today_and_future(self):
        today = date(2026, 12, 6)
        source_dates = {
            today - timedelta(days=1),
            today,
            today + timedelta(days=1),
        }

        self.assertEqual(
            source_coverage_dates(source_dates, today=today),
            (date(2026, 12, 5), date(2026, 12, 5)),
        )
        self.assertEqual(
            source_coverage_dates(source_dates, today=today, include_today=True),
            (date(2026, 12, 5), today),
        )
        self.assertEqual(
            limit_to_historical_range(
                date(2026, 12, 1),
                date(2027, 1, 1),
                today=today,
            ),
            (date(2026, 12, 1), date(2026, 12, 5)),
        )

    def test_invalid_configuration_has_actionable_error(self):
        invalid_path = Path(self.tempdir.name) / "invalid.yaml"
        invalid_path.write_text(
            """
schedule_start: "2026-01-01"
meeting_schedule:
  - valid_from: null
    valid_until: null
    weekday: tuesday
    occurrences: [0]
meeting_exceptions: {}
""",
            encoding="utf-8",
        )

        with self.assertRaisesRegex(ClubConfigError, "occurrences"):
            load_club_config(invalid_path)

    def test_role_history_import_discovers_nested_exports_and_deduplicates_overlap(self):
        with TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            nested = root / "Mitglieder" / "archive"
            nested.mkdir(parents=True)
            html = """
            <table class="forumline">
              <tr><td>Name</td><td>01 Sep. 26</td></tr>
              <tr><td>Redner/-in</td>
                <td><a href="profile?mode=viewprofile&amp;u=42">Synthetic Member</a></td>
              </tr>
            </table>
            """
            (root / "Rollen nach Treffen direct.html").write_text(
                html, encoding="utf-8"
            )
            (nested / "Rollen nach Treffen nested.html").write_text(
                html, encoding="utf-8"
            )
            (root / "unrelated.html").write_text(html, encoding="utf-8")

            imported = load_role_history_exports(root)

            self.assertEqual(imported.meeting_dates, {date(2026, 9, 1)})
            self.assertEqual(len(imported.role_entries), 1)
            self.assertEqual(imported.role_entries[0].role_key, "speaker")
