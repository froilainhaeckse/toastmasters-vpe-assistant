from datetime import date, timedelta
import unittest

from src.toastmasters_vpe.models import Member, RoleEntry
from src.toastmasters_vpe.stats import build_member_stats


class MemberStatsMilestoneTests(unittest.TestCase):
    def test_member_stats_exposes_first_dates_and_milestones(self):
        member = Member(name="Sample Member Alpha")
        entries = [
            RoleEntry(
                date="2026-01-10",
                role="Timer",
                role_key="timer",
                member_name="Sample Member Alpha",
            ),
            RoleEntry(
                date="2026-02-14",
                role="Speaker",
                role_key="speaker",
                member_name="Sample Member Alpha",
            ),
            RoleEntry(
                date="2026-03-20",
                role="Evaluator",
                role_key="evaluator",
                member_name="Sample Member Alpha",
            ),
            RoleEntry(
                date="2026-04-15",
                role="Toastmaster",
                role_key="toastmaster",
                member_name="Sample Member Alpha",
            ),
            RoleEntry(
                date="2026-05-05",
                role="Table Topics Master",
                role_key="table_topics_master",
                member_name="Sample Member Alpha",
            ),
        ]

        stats = build_member_stats([member], entries)[0]

        self.assertTrue(stats.has_role("speaker"))
        self.assertFalse(stats.has_role("grammarian"))
        self.assertEqual(stats.first_speech_date(), date(2026, 2, 14))
        self.assertEqual(stats.first_role_date("timer"), date(2026, 1, 10))
        self.assertIsNone(stats.first_role_date("grammarian"))
        self.assertTrue(stats.has_done_first_speech())
        self.assertTrue(stats.has_done_evaluator())
        self.assertTrue(stats.has_done_tmod())
        self.assertTrue(stats.has_done_tt_master())

    def test_member_stats_milestones_are_false_without_matching_roles(self):
        member = Member(name="Sample Member Beta")
        entries = [
            RoleEntry(
                date="2026-01-10",
                role="Timer",
                role_key="timer",
                member_name="Sample Member Beta",
            ),
        ]

        stats = build_member_stats([member], entries)[0]

        self.assertFalse(stats.has_done_first_speech())
        self.assertFalse(stats.has_done_evaluator())
        self.assertFalse(stats.has_done_tmod())
        self.assertFalse(stats.has_done_tt_master())
        self.assertIsNone(stats.first_speech_date())

    def test_future_roles_are_excluded_from_participation_history(self):
        today = date.today()
        member = Member(name="Sample Member Alpha")
        entries = [
            RoleEntry(
                date=(today - timedelta(days=10)).isoformat(),
                role="Timer",
                role_key="timer",
                member_name="Sample Member Alpha",
            ),
            RoleEntry(
                date=(today + timedelta(days=10)).isoformat(),
                role="Speaker",
                role_key="speaker",
                member_name="Sample Member Alpha",
            ),
        ]

        stats = build_member_stats([member], entries)[0]

        self.assertEqual(stats.last_seen(), today - timedelta(days=10))
        self.assertEqual(stats.days_since_last_role(), 10)
        self.assertEqual(stats.count("speaker"), 0)
        self.assertFalse(stats.has_done_first_speech())
