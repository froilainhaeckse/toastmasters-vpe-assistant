from datetime import date, timedelta
import unittest

from src.toastmasters_vpe.models import Member, RoleEntry
from src.toastmasters_vpe.newcomers import build_new_member_progress
from src.toastmasters_vpe.stats import build_member_stats


class NewMemberProgressTests(unittest.TestCase):
    def test_reports_members_joined_within_the_last_year_and_first_speech_status(self):
        today = date(2026, 9, 2)
        members = [
            Member(name="Recent Speaker", join_date=today - timedelta(days=365)),
            Member(name="Recent Newcomer", join_date=today - timedelta(days=20)),
            Member(name="Planned Speaker", join_date=today - timedelta(days=10)),
            Member(name="Longstanding Member", join_date=today - timedelta(days=366)),
            Member(name="No Join Date"),
        ]
        entries = [
            RoleEntry(
                date="2026-08-20",
                role="Speaker",
                role_key="speaker",
                member_name="Recent Speaker",
            ),
            RoleEntry(
                date="2026-09-15",
                role="Speaker",
                role_key="speaker",
                member_name="Planned Speaker",
            )
        ]

        stats = build_member_stats(members, entries, as_of_date=today)
        progress = build_new_member_progress(stats, as_of_date=today)

        self.assertEqual(
            [
                (item.member_name, item.first_speech_date, item.planned_first_speech_date)
                for item in progress
            ],
            [
                ("Recent Speaker", date(2026, 8, 20), None),
                ("Recent Newcomer", None, None),
                ("Planned Speaker", None, date(2026, 9, 15)),
            ],
        )
