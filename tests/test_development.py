from datetime import date
import unittest

from src.toastmasters_vpe.development import build_member_development
from src.toastmasters_vpe.models import Member, RoleEntry
from src.toastmasters_vpe.stats import build_member_stats


class MemberDevelopmentTests(unittest.TestCase):
    def test_reports_active_member_milestones_and_planned_first_speech(self):
        members = [
            Member(name="Complete Member", join_date=date(2026, 1, 1)),
            Member(name="Planned Member", join_date=date(2026, 2, 1)),
            Member(name="Inactive Member", status="Inactive Member"),
        ]
        entries = [
            RoleEntry("2026-01-10", "Speaker", "speaker", "Complete Member"),
            RoleEntry("2026-01-17", "Evaluator", "evaluator", "Complete Member"),
            RoleEntry("2026-01-24", "TT Master", "table_topics_master", "Complete Member"),
            RoleEntry("2026-01-31", "Toastmaster", "toastmaster", "Complete Member"),
            RoleEntry("2026-09-15", "Speaker", "speaker", "Planned Member"),
        ]

        stats = build_member_stats(members, entries, as_of_date=date(2026, 9, 2))
        development = build_member_development(stats)

        self.assertEqual([item.member_name for item in development], ["Planned Member", "Complete Member"])
        self.assertEqual(development[1].first_speech_date, date(2026, 1, 10))
        self.assertEqual(development[1].first_evaluator_date, date(2026, 1, 17))
        self.assertEqual(development[1].first_tt_master_date, date(2026, 1, 24))
        self.assertEqual(development[1].first_toastmaster_date, date(2026, 1, 31))
        self.assertEqual(development[0].planned_first_speech_date, date(2026, 9, 15))
        self.assertIsNone(development[0].first_speech_date)
