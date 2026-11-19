from datetime import date, timedelta
import unittest

from src.toastmasters_vpe.models import Meeting, Member, RoleEntry
from src.toastmasters_vpe.recommendations import (
    build_meeting_recommendations,
    recommend_members_for_role,
)
from src.toastmasters_vpe.stats import build_member_stats


def role_entry(member_name: str, role_key: str, days_ago: int) -> RoleEntry:
    return RoleEntry(
        date=(date.today() - timedelta(days=days_ago)).isoformat(),
        role=role_key.replace("_", " ").title(),
        role_key=role_key,
        member_name=member_name,
    )


class RecommendationTests(unittest.TestCase):
    def test_speaker_recommendations_deprioritize_members_without_current_engagement(self):
        members = [
            Member(name="Formerly Active"),
            Member(name="Currently Active"),
        ]
        entries = [
            role_entry("Formerly Active", "timer", 160),
            role_entry("Currently Active", "timer", 10),
            role_entry("Currently Active", "speaker", 20),
        ]

        stats = build_member_stats(members, entries)
        recommendations = recommend_members_for_role(stats, "speaker", limit=2)

        self.assertEqual(
            [recommendation.member_name for recommendation in recommendations],
            ["Currently Active", "Formerly Active"],
        )
        self.assertEqual(recommendations[1].scoring.inactivity_adjustment, -2)

    def test_recommendations_skip_inactive_members(self):
        members = [
            Member(name="Active Person"),
            Member(name="Inactive Person", status="Inactive Member"),
        ]
        entries = [role_entry("Active Person", "timer", 10)]

        stats = build_member_stats(members, entries)
        recommendations = recommend_members_for_role(stats, "speaker", limit=3)

        self.assertEqual([item.member_name for item in recommendations], ["Active Person"])

    def test_speaker_recommendations_prioritize_new_members(self):
        today = date.today()
        members = [
            Member(name="New Member", join_date=today - timedelta(days=30)),
            Member(name="Longstanding Member", join_date=today - timedelta(days=700)),
        ]
        entries = [
            role_entry("Longstanding Member", "timer", 10),
        ]

        stats = build_member_stats(members, entries)
        recommendations = recommend_members_for_role(stats, "speaker")

        self.assertEqual(
            [recommendation.member_name for recommendation in recommendations],
            ["New Member", "Longstanding Member"],
        )
        self.assertEqual(recommendations[0].scoring.newcomer_priority, 3)

    def test_evaluator_requires_two_completed_speeches(self):
        members = [Member(name="One Speech"), Member(name="Two Speeches")]
        entries = [
            role_entry("One Speech", "speaker", 20),
            role_entry("One Speech", "timer", 10),
            role_entry("Two Speeches", "speaker", 30),
            role_entry("Two Speeches", "speaker", 20),
            role_entry("Two Speeches", "timer", 10),
        ]

        stats = build_member_stats(members, entries)
        recommendations = recommend_members_for_role(stats, "evaluator")

        self.assertEqual([recommendation.member_name for recommendation in recommendations], ["Two Speeches"])

    def test_toastmaster_requires_speaking_evaluation_and_broad_experience(self):
        members = [
            Member(name="Experienced"),
            Member(name="Newcomer"),
        ]
        entries = [
            role_entry("Experienced", "speaker", 90),
            role_entry("Experienced", "evaluator", 70),
            role_entry("Experienced", "timer", 60),
            role_entry("Experienced", "grammarian", 50),
            role_entry("Experienced", "table_topics_master", 35),
        ]

        stats = build_member_stats(members, entries)
        recommendations = recommend_members_for_role(stats, "toastmaster", limit=3)

        self.assertEqual([item.member_name for item in recommendations], ["Experienced"])

    def test_evaluator_requires_speaking_experience_and_explains_fit(self):
        members = [
            Member(name="Speaker"),
            Member(name="Role Holder"),
        ]
        entries = [
            role_entry("Speaker", "speaker", 80),
            role_entry("Speaker", "speaker", 70),
            role_entry("Role Holder", "timer", 100),
            role_entry("Role Holder", "grammarian", 90),
        ]

        stats = build_member_stats(members, entries)
        recommendations = recommend_members_for_role(stats, "evaluator")

        self.assertEqual([item.member_name for item in recommendations], ["Speaker"])
        self.assertIn("eigene Rednerfahrung", recommendations[0].rationale)
        self.assertIn("Erstmals Evaluator", recommendations[0].rationale)
        self.assertIn("Letzte vergleichbare Rolle: bislang nie", recommendations[0].rationale)
        self.assertIn("Aktivität der letzten 90 Tage", recommendations[0].rationale)

    def test_recommendations_require_recorded_participation(self):
        members = [
            Member(name="Participated"),
            Member(name="No History"),
        ]
        entries = [role_entry("Participated", "timer", 10)]

        stats = build_member_stats(members, entries)
        recommendations = recommend_members_for_role(stats, "speaker")

        self.assertEqual([item.member_name for item in recommendations], ["Participated"])

    def test_recommendations_use_development_rotation_and_engagement_tiers(self):
        members = [
            Member(name="First Evaluator"),
            Member(name="Overcommitted Evaluator"),
        ]
        entries = [
            role_entry("First Evaluator", "speaker", 100),
            role_entry("First Evaluator", "speaker", 90),
            role_entry("First Evaluator", "timer", 10),
            role_entry("Overcommitted Evaluator", "speaker", 200),
            role_entry("Overcommitted Evaluator", "speaker", 190),
            role_entry("Overcommitted Evaluator", "timer", 1),
            role_entry("Overcommitted Evaluator", "grammarian", 2),
            role_entry("Overcommitted Evaluator", "ah_counter", 3),
            role_entry("Overcommitted Evaluator", "listener", 4),
        ]

        stats = build_member_stats(members, entries)
        recommendations = recommend_members_for_role(stats, "evaluator")

        self.assertEqual(recommendations[0].member_name, "First Evaluator")
        self.assertEqual(recommendations[0].scoring.development_priority, 3)
        self.assertEqual(recommendations[0].scoring.rotation_priority, 0)
        self.assertEqual(recommendations[0].scoring.engagement_adjustment, 0)
        self.assertEqual(recommendations[0].scoring.total_score, 3)
        self.assertEqual(recommendations[1].scoring.engagement_adjustment, -1)
        self.assertIn("Eignungswert: Entwicklung 3/3", recommendations[0].rationale)

    def test_recommendations_prioritize_development_over_role_rotation(self):
        members = [
            Member(name="Development Candidate"),
            Member(name="Rotation Candidate"),
        ]
        entries = [
            role_entry("Development Candidate", "speaker", 30),
            role_entry("Development Candidate", "speaker", 20),
            role_entry("Rotation Candidate", "speaker", 30),
            role_entry("Rotation Candidate", "speaker", 20),
            role_entry("Rotation Candidate", "evaluator", 200),
        ]

        stats = build_member_stats(members, entries)
        recommendations = recommend_members_for_role(stats, "evaluator")

        self.assertEqual(
            [recommendation.member_name for recommendation in recommendations],
            ["Development Candidate", "Rotation Candidate"],
        )

    def test_evaluator_requires_a_speech_in_the_last_24_months(self):
        members = [
            Member(name="Recent Speaker"),
            Member(name="Former Speaker"),
        ]
        entries = [
            role_entry("Recent Speaker", "speaker", 700),
            role_entry("Recent Speaker", "speaker", 600),
            role_entry("Recent Speaker", "timer", 10),
            role_entry("Former Speaker", "speaker", 800),
            role_entry("Former Speaker", "speaker", 790),
            role_entry("Former Speaker", "timer", 10),
        ]

        stats = build_member_stats(members, entries)
        recommendations = recommend_members_for_role(stats, "evaluator")

        self.assertEqual([item.member_name for item in recommendations], ["Recent Speaker"])

    def test_general_evaluator_requires_recent_leadership_experience(self):
        members = [
            Member(name="Ready"),
            Member(name="No Recent Leadership"),
        ]
        entries = [
            *(role_entry("Ready", "evaluator", days) for days in (100, 90, 80)),
            role_entry("Ready", "toastmaster", 60),
            role_entry("Ready", "timer", 50),
            *(
                role_entry("No Recent Leadership", "evaluator", days)
                for days in (100, 90, 80)
            ),
            role_entry("No Recent Leadership", "toastmaster", 400),
            role_entry("No Recent Leadership", "timer", 50),
        ]

        stats = build_member_stats(members, entries)
        recommendations = recommend_members_for_role(stats, "general_evaluator")

        self.assertEqual([item.member_name for item in recommendations], ["Ready"])

    def test_leadership_roles_have_a_two_meeting_cooldown(self):
        meeting_dates = [
            date.today() + timedelta(days=7 * index)
            for index in range(1, 4)
        ]
        meetings = {
            meeting_date.isoformat(): Meeting(date=meeting_date.isoformat())
            for meeting_date in meeting_dates
        }
        for meeting in meetings.values():
            for role_key, slot_count in (
                ("speaker", 3),
                ("evaluator", 3),
                ("table_topics_master", 1),
                ("general_evaluator", 1),
                ("timer", 1),
                ("grammarian", 1),
            ):
                for slot in range(slot_count):
                    meeting.add_role(
                        RoleEntry(
                            date=meeting.date,
                            role=role_key,
                            role_key=role_key,
                            member_name=f"{meeting.date}-{role_key}-{slot}",
                        )
                    )

        first_meeting = meetings[meeting_dates[0].isoformat()]
        first_meeting.add_role(
            RoleEntry(
                date=first_meeting.date,
                role="toastmaster",
                role_key="toastmaster",
                member_name="Leader",
            )
        )
        members = [Member(name="Leader"), Member(name="Backup")]
        entries = [
            role_entry(name, "speaker", 120)
            for name in ("Leader", "Backup")
        ] + [
            role_entry(name, "evaluator", 110)
            for name in ("Leader", "Backup")
        ] + [
            role_entry(name, "timer", 100)
            for name in ("Leader", "Backup")
        ] + [
            role_entry(name, "grammarian", 90)
            for name in ("Leader", "Backup")
        ] + [
            role_entry(name, "table_topics_master", 80)
            for name in ("Leader", "Backup")
        ]
        stats = build_member_stats(members, entries)

        recommendations = build_meeting_recommendations(stats, meetings)
        recommended_toastmasters = [
            recommendation.member_name
            for meeting in recommendations
            for recommendation in meeting.role_recommendations.get("toastmaster", [])
        ]

        self.assertEqual(recommended_toastmasters.count("Leader"), 0)

    def test_adjacent_meeting_assignment_uses_an_alternative_candidate(self):
        first_date = date.today() + timedelta(days=7)
        second_date = date.today() + timedelta(days=14)
        first_meeting = Meeting(date=first_date.isoformat())
        second_meeting = Meeting(date=second_date.isoformat())
        self._fill_roles_except(first_meeting, "timer")
        self._fill_roles_except(second_meeting, None)
        second_meeting.add_role(
            RoleEntry(
                date=second_meeting.date,
                role="speaker",
                role_key="speaker",
                member_name="Ada",
            )
        )
        members = [Member(name="Ada"), Member(name="Ben")]
        entries = [
            role_entry("Ada", "timer", 200),
            role_entry("Ada", "speaker", 10),
            role_entry("Ben", "timer", 100),
            role_entry("Ben", "speaker", 10),
        ]
        stats = build_member_stats(members, entries)

        recommendations = build_meeting_recommendations(
            stats,
            {
                first_meeting.date: first_meeting,
                second_meeting.date: second_meeting,
            },
        )

        self.assertEqual(
            recommendations[0].role_recommendations["timer"][0].member_name,
            "Ada",
        )
        self.assertEqual(
            recommendations[0].role_recommendations["timer"][0]
            .scoring.engagement_adjustment,
            -1,
        )
        self.assertIn(
            "Ben",
            [
                recommendation.member_name
                for recommendation in recommendations[0].role_recommendations["timer"]
            ],
        )

    def test_adjacent_meeting_assignment_falls_back_when_no_alternative_exists(self):
        first_date = date.today() + timedelta(days=7)
        second_date = date.today() + timedelta(days=14)
        first_meeting = Meeting(date=first_date.isoformat())
        second_meeting = Meeting(date=second_date.isoformat())
        self._fill_roles_except(first_meeting, "timer")
        self._fill_roles_except(second_meeting, None)
        second_meeting.add_role(
            RoleEntry(
                date=second_meeting.date,
                role="speaker",
                role_key="speaker",
                member_name="Ada",
            )
        )
        stats = build_member_stats(
            [Member(name="Ada")],
            [
                role_entry("Ada", "timer", 200),
                role_entry("Ada", "speaker", 10),
            ],
        )

        recommendations = build_meeting_recommendations(
            stats,
            {
                first_meeting.date: first_meeting,
                second_meeting.date: second_meeting,
            },
        )

        self.assertEqual(
            [
                recommendation.member_name
                for recommendation in recommendations[0].role_recommendations["timer"]
            ],
            ["Ada"],
        )

    def test_invitation_mode_allows_candidates_for_multiple_roles(self):
        meeting_date = date.today() + timedelta(days=7)
        meeting = Meeting(date=meeting_date.isoformat())
        self._fill_roles_except(meeting, {"timer", "grammarian"})
        stats = build_member_stats(
            [Member(name="Ada")],
            [
                role_entry("Ada", "timer", 100),
                role_entry("Ada", "grammarian", 100),
                role_entry("Ada", "speaker", 10),
            ],
        )

        recommendations = build_meeting_recommendations(
            stats,
            {meeting.date: meeting},
        )[0].role_recommendations

        self.assertEqual(
            [item.member_name for item in recommendations["timer"]],
            ["Ada"],
        )
        self.assertEqual(
            [item.member_name for item in recommendations["grammarian"]],
            ["Ada"],
        )

    def test_tier_c_fallback_uses_experience_then_recent_workload(self):
        members = [
            Member(name="Low Workload"),
            Member(name="High Workload"),
        ]
        entries = [
            role_entry("Low Workload", "timer", 60),
            role_entry("Low Workload", "timer", 200),
            role_entry("Low Workload", "timer", 210),
            role_entry("High Workload", "timer", 10),
            role_entry("High Workload", "timer", 20),
            role_entry("High Workload", "timer", 30),
        ]
        stats = build_member_stats(members, entries)

        recommendations = recommend_members_for_role(stats, "timer")

        self.assertEqual(
            [item.member_name for item in recommendations],
            ["Low Workload", "High Workload"],
        )
        self.assertTrue(
            all(
                item.selection_basis == "experience_fallback"
                for item in recommendations
            )
        )
        self.assertIn("Entwicklungs-Tier A oder B", recommendations[0].rationale)


    @staticmethod
    def _fill_roles_except(
        meeting: Meeting,
        roles_to_leave_open: str | set[str] | None,
    ) -> None:
        if isinstance(roles_to_leave_open, str):
            roles_to_leave_open = {roles_to_leave_open}
        elif roles_to_leave_open is None:
            roles_to_leave_open = set()

        for role_key, slot_count in (
            ("speaker", 3),
            ("evaluator", 3),
            ("table_topics_master", 1),
            ("toastmaster", 1),
            ("general_evaluator", 1),
            ("timer", 1),
            ("grammarian", 1),
        ):
            if role_key in roles_to_leave_open:
                continue
            for slot in range(slot_count):
                meeting.add_role(
                    RoleEntry(
                        date=meeting.date,
                        role=role_key,
                        role_key=role_key,
                        member_name=f"{meeting.date}-{role_key}-{slot}",
                    )
                )

    def test_meeting_recommendations_exclude_signed_up_members(self):
        meeting_date = date.today() + timedelta(days=7)
        members = [
            Member(name="Scheduled Speaker"),
            Member(name="Ada"),
            Member(name="Ben"),
            Member(name="Cora"),
            Member(name="Dan"),
            Member(name="Eve"),
            Member(name="Finn"),
            Member(name="Gail"),
            Member(name="Hugo"),
        ]
        entries = [
            role_entry(member.name, "timer", 120)
            for member in members
            if member.name != "Scheduled Speaker"
        ]
        scheduled_speech = RoleEntry(
            date=meeting_date.isoformat(),
            role="Redner/-in",
            role_key="speaker",
            member_name="Scheduled Speaker",
        )
        meeting = Meeting(date=meeting_date.isoformat())
        meeting.add_role(scheduled_speech)
        stats = build_member_stats(members, entries + [scheduled_speech])

        recommendations = build_meeting_recommendations(
            stats,
            {meeting.date: meeting},
            limit_per_role=1,
        )

        self.assertEqual(len(recommendations), 1)
        suggested_names = {
            recommendation.member_name
            for role_recommendations in recommendations[0].role_recommendations.values()
            for recommendation in role_recommendations
        }
        self.assertNotIn("Scheduled Speaker", suggested_names)

    def test_meeting_recommendations_skip_past_meetings(self):
        past_meeting = Meeting(date=(date.today() - timedelta(days=1)).isoformat())
        future_meeting = Meeting(date=(date.today() + timedelta(days=1)).isoformat())
        stats = build_member_stats([Member(name="Ada")], [])

        recommendations = build_meeting_recommendations(
            stats,
            {
                past_meeting.date: past_meeting,
                future_meeting.date: future_meeting,
            },
        )

        self.assertEqual(
            [item.meeting_date for item in recommendations],
            [date.today() + timedelta(days=1)],
        )

    def test_meeting_recommendations_skip_filled_speaker_slots(self):
        meeting_date = date.today() + timedelta(days=7)
        meeting = Meeting(date=meeting_date.isoformat())
        for name in ("Ada", "Ben", "Cora"):
            meeting.add_role(
                RoleEntry(
                    date=meeting.date,
                    role="Redner/-in",
                    role_key="speaker",
                    member_name=name,
                )
            )
        members = [Member(name=name) for name in ("Ada", "Ben", "Cora", "Dan")]
        stats = build_member_stats(members, meeting.role_entries)

        recommendations = build_meeting_recommendations(
            stats,
            {meeting.date: meeting},
        )

        self.assertNotIn(
            "speaker",
            recommendations[0].role_recommendations,
        )
