from datetime import date, timedelta
import unittest

from src.toastmasters_vpe.models import Meeting, Member, RoleEntry
from src.toastmasters_vpe.recommendations import (
    ROLE_PROFILES,
    build_meeting_recommendations,
    load_recommendation_settings,
    recommend_members_for_role,
)
from src.toastmasters_vpe.stats import build_member_stats


AS_OF = date(2026, 12, 6)


def role_entry(member_name: str, role_key: str, days_ago: int) -> RoleEntry:
    return RoleEntry(
        date=(AS_OF - timedelta(days=days_ago)).isoformat(),
        role=role_key.replace("_", " ").title(),
        role_key=role_key,
        member_name=member_name,
    )


class RecommendationTests(unittest.TestCase):
    def test_supporting_role_experience_without_speech_is_not_ttm_development(self):
        members = [Member(name="New Member")]
        stats = build_member_stats(
            members,
            [role_entry("New Member", "timer", 30)],
            as_of_date=AS_OF,
        )

        recommendations = recommend_members_for_role(stats, "table_topics_master")

        self.assertEqual(recommendations, [])

    def test_one_speech_meets_basic_evaluator_guideline(self):
        members = [Member(name="One Speech")]
        stats = build_member_stats(
            members,
            [role_entry("One Speech", "speaker", 30)],
            as_of_date=AS_OF,
        )

        recommendations = recommend_members_for_role(stats, "evaluator")

        self.assertEqual([item.member_name for item in recommendations], ["One Speech"])
        self.assertEqual(recommendations[0].category, "development")
        self.assertEqual(recommendations[0].guideline_level, "basic")
        self.assertEqual(recommendations[0].relevant_role_counts, (("speeches", 1),))
        self.assertEqual(recommendations[0].days_since_relevant_role, 30)

    def test_empty_guideline_is_basic_not_preferred(self):
        members = [Member(name="New Member")]
        stats = build_member_stats(members, [], as_of_date=AS_OF)

        recommendations = recommend_members_for_role(stats, "timer")

        self.assertEqual(recommendations[0].guideline_level, "basic")

    def test_guest_placeholder_is_excluded_without_losing_role_history(self):
        members = [Member(name="Gast BRK"), Member(name="Active Member")]
        stats = build_member_stats(
            members,
            [
                role_entry("Gast BRK", "speaker", 30),
                role_entry("Active Member", "speaker", 30),
            ],
            as_of_date=AS_OF,
        )

        recommendations = recommend_members_for_role(
            stats,
            "speaker",
            excluded_member_name_patterns=(r"^(gast|guest)\b",),
        )

        self.assertEqual([item.member_name for item in recommendations], ["Active Member"])
        self.assertEqual(stats[0].count("speaker"), 1)

    def test_two_speeches_meet_preferred_evaluator_guideline(self):
        members = [Member(name="Two Speeches")]
        stats = build_member_stats(
            members,
            [
                role_entry("Two Speeches", "speaker", 30),
                role_entry("Two Speeches", "speaker", 20),
            ],
            as_of_date=AS_OF,
        )

        recommendations = recommend_members_for_role(stats, "evaluator")

        self.assertEqual(recommendations[0].guideline_level, "preferred")

    def test_speech_and_evaluation_can_suggest_toastmaster_without_ttm(self):
        members = [Member(name="Leadership Candidate")]
        stats = build_member_stats(
            members,
            [
                role_entry("Leadership Candidate", "speaker", 30),
                role_entry("Leadership Candidate", "speaker", 20),
                role_entry("Leadership Candidate", "evaluator", 10),
            ],
            as_of_date=AS_OF,
        )

        recommendations = recommend_members_for_role(stats, "toastmaster")

        self.assertEqual([item.member_name for item in recommendations], ["Leadership Candidate"])
        self.assertEqual(recommendations[0].guideline_level, "basic")

    def test_existing_role_experience_is_rotation_even_without_other_milestones(self):
        members = [Member(name="Experienced Toastmaster")]
        stats = build_member_stats(
            members,
            [role_entry("Experienced Toastmaster", "toastmaster", 200)],
            as_of_date=AS_OF,
        )

        recommendations = recommend_members_for_role(stats, "toastmaster")

        self.assertEqual(recommendations[0].category, "rotation")
        self.assertEqual(recommendations[0].prior_role_count, 1)

    def test_rotation_candidates_are_sorted_by_time_since_selected_role(self):
        members = [
            Member(name="Recent Rotation"),
            Member(name="Long Ago Rotation"),
        ]
        stats = build_member_stats(
            members,
            [
                role_entry("Recent Rotation", "timer", 30),
                role_entry("Long Ago Rotation", "timer", 200),
            ],
            as_of_date=AS_OF,
        )

        recommendations = recommend_members_for_role(stats, "timer")

        self.assertEqual(
            [item.member_name for item in recommendations],
            ["Recent Rotation", "Long Ago Rotation"],
        )

    def test_recent_activity_precedes_less_recent_rotation(self):
        members = [
            Member(name="Recent Role Activity"),
            Member(name="Less Recent Role Activity"),
        ]
        stats = build_member_stats(
            members,
            [
                role_entry("Recent Role Activity", "timer", 200),
                role_entry("Recent Role Activity", "speaker", 30),
                role_entry("Less Recent Role Activity", "timer", 200),
                role_entry("Less Recent Role Activity", "speaker", 120),
            ],
            as_of_date=AS_OF,
        )

        recommendations = recommend_members_for_role(stats, "timer")

        self.assertEqual(
            [item.member_name for item in recommendations],
            ["Recent Role Activity", "Less Recent Role Activity"],
        )
        self.assertEqual(recommendations[0].activity_category, "recent")
        self.assertEqual(recommendations[1].activity_category, "less_recent")

    def test_role_order_is_preserved_within_recent_activity_group(self):
        members = [
            Member(name="Recent Timer Long Ago"),
            Member(name="Recent Timer Recently"),
        ]
        stats = build_member_stats(
            members,
            [
                role_entry("Recent Timer Long Ago", "timer", 80),
                role_entry("Recent Timer Recently", "timer", 20),
            ],
            as_of_date=AS_OF,
        )

        recommendations = recommend_members_for_role(stats, "timer")

        self.assertEqual(
            [item.member_name for item in recommendations],
            ["Recent Timer Long Ago", "Recent Timer Recently"],
        )

    def test_speech_counts_as_recent_general_role_activity(self):
        members = [Member(name="Recent Speaker")]
        stats = build_member_stats(
            members,
            [role_entry("Recent Speaker", "speaker", 30)],
            as_of_date=AS_OF,
        )

        recommendations = recommend_members_for_role(stats, "evaluator")

        self.assertEqual(recommendations[0].activity_category, "recent")
        self.assertEqual(recommendations[0].days_since_any_role, 30)

    def test_recent_activity_threshold_can_be_overridden(self):
        members = [Member(name="Older Speaker")]
        stats = build_member_stats(
            members,
            [role_entry("Older Speaker", "speaker", 30)],
            as_of_date=AS_OF,
        )

        recommendations = recommend_members_for_role(
            stats,
            "evaluator",
            recent_activity_days=20,
        )

        self.assertEqual(recommendations[0].activity_category, "less_recent")

    def test_upcoming_assignment_does_not_make_member_recently_active(self):
        members = [Member(name="Upcoming Only")]
        entries = [
            RoleEntry(
                date="2026-12-20",
                role="Speaker",
                role_key="speaker",
                member_name="Upcoming Only",
            )
        ]
        stats = build_member_stats(members, entries, as_of_date=AS_OF)

        recommendations = recommend_members_for_role(stats, "speaker")

        self.assertEqual(recommendations[0].activity_category, "none")
        self.assertIsNone(recommendations[0].days_since_any_role)

    def test_member_without_roles_remains_development_candidate(self):
        members = [Member(name="New Member")]
        stats = build_member_stats(members, [], as_of_date=AS_OF)

        recommendations = recommend_members_for_role(stats, "speaker")

        self.assertEqual([item.member_name for item in recommendations], ["New Member"])
        self.assertEqual(recommendations[0].activity_category, "none")

    def test_upcoming_roles_do_not_count_as_experience(self):
        members = [Member(name="Upcoming Only")]
        entries = [
            RoleEntry(
                date="2026-12-20",
                role="Evaluator",
                role_key="evaluator",
                member_name="Upcoming Only",
            )
        ]
        stats = build_member_stats(members, entries, as_of_date=AS_OF)

        recommendations = recommend_members_for_role(stats, "evaluator")

        self.assertEqual(recommendations, [])

    def test_assigned_members_are_separate_from_primary_suggestions(self):
        meeting_date = date(2026, 12, 20)
        meeting = Meeting(date=meeting_date.isoformat())
        assigned = RoleEntry(
            date=meeting.date,
            role="Speaker",
            role_key="speaker",
            member_name="Already Assigned",
        )
        meeting.add_role(assigned)
        members = [
            Member(name="Already Assigned"),
            Member(name="Rotation Candidate"),
        ]
        stats = build_member_stats(
            members,
            [
                assigned,
                role_entry("Already Assigned", "speaker", 100),
                role_entry("Rotation Candidate", "speaker", 200),
            ],
            as_of_date=AS_OF,
        )

        result = build_meeting_recommendations(
            stats,
            {meeting.date: meeting},
            as_of_date=AS_OF,
        )[0]

        self.assertEqual(result.assigned_members["speaker"], ("Already Assigned",))
        self.assertNotIn(
            "Already Assigned",
            [item.member_name for item in result.role_recommendations["speaker"]],
        )

    def test_adjacent_assignments_are_visible_as_context(self):
        previous = Meeting(date="2026-12-05")
        target = Meeting(date="2026-12-20")
        following = Meeting(date="2026-12-27")
        previous.add_role(
            RoleEntry(
                date=previous.date,
                role="Speaker",
                role_key="speaker",
                member_name="Candidate",
            )
        )
        following.add_role(
            RoleEntry(
                date=following.date,
                role="Evaluator",
                role_key="evaluator",
                member_name="Candidate",
            )
        )
        members = [Member(name="Candidate")]
        stats = build_member_stats(
            members,
            [role_entry("Candidate", "timer", 200)],
            as_of_date=AS_OF,
        )

        result = build_meeting_recommendations(
            stats,
            {
                previous.date: previous,
                target.date: target,
                following.date: following,
            },
            as_of_date=AS_OF,
        )[0]
        timer_candidate = result.role_recommendations["timer"][0]

        self.assertEqual(
            timer_candidate.nearby_assignments,
            ("2026-12-05 Speaker", "2026-12-27 Evaluator"),
        )

    def test_inactive_members_are_not_recommended(self):
        members = [
            Member(name="Active Person"),
            Member(name="Inactive Person", status="Inactive Member"),
        ]
        stats = build_member_stats(
            members,
            [
                role_entry("Active Person", "timer", 30),
                role_entry("Inactive Person", "timer", 30),
            ],
            as_of_date=AS_OF,
        )

        recommendations = recommend_members_for_role(stats, "timer")

        self.assertEqual([item.member_name for item in recommendations], ["Active Person"])

    def test_meeting_recommendations_skip_past_meetings_and_filled_slots(self):
        past = Meeting(date="2026-12-01")
        future = Meeting(date="2026-12-20")
        for name in ("Ada", "Ben", "Cora"):
            future.add_role(
                RoleEntry(
                    date=future.date,
                    role="Speaker",
                    role_key="speaker",
                    member_name=name,
                )
            )
        members = [Member(name=name) for name in ("Ada", "Ben", "Cora", "Dan")]
        stats = build_member_stats(members, future.role_entries, as_of_date=AS_OF)

        recommendations = build_meeting_recommendations(
            stats,
            {past.date: past, future.date: future},
            as_of_date=AS_OF,
        )

        self.assertEqual([item.meeting_date for item in recommendations], [date.fromisoformat(future.date)])
        self.assertNotIn("speaker", recommendations[0].role_recommendations)

    def test_meeting_recommendations_can_select_date_and_roles(self):
        first = Meeting(date="2026-12-20")
        second = Meeting(date="2027-01-03")
        members = [Member(name="Candidate")]
        stats = build_member_stats(
            members,
            [role_entry("Candidate", "speaker", 30)],
            as_of_date=AS_OF,
        )

        recommendations = build_meeting_recommendations(
            stats,
            {first.date: first, second.date: second},
            as_of_date=AS_OF,
            meeting_date=date(2027, 1, 3),
            role_keys=("evaluator",),
        )

        self.assertEqual([item.meeting_date for item in recommendations], [date(2027, 1, 3)])
        self.assertEqual(set(recommendations[0].role_recommendations), {"evaluator"})

    def test_recommendation_settings_define_default_scope_and_limit(self):
        settings = load_recommendation_settings()

        self.assertEqual(
            settings.default_role_keys,
            (
                "speaker",
                "evaluator",
                "table_topics_master",
                "toastmaster",
                "general_evaluator",
            ),
        )
        self.assertEqual(settings.display_limit, 5)
        self.assertEqual(settings.recent_activity_days, 90)
        self.assertIn("president", settings.excluded_role_keys)

    def test_recommendation_output_contains_no_suitability_scores(self):
        members = [Member(name="Rotation Candidate")]
        stats = build_member_stats(
            members,
            [role_entry("Rotation Candidate", "timer", 200)],
            as_of_date=AS_OF,
        )

        recommendation = recommend_members_for_role(stats, "timer")[0]

        self.assertFalse(hasattr(recommendation, "suitability_score"))
        self.assertFalse(hasattr(recommendation, "scoring"))

    def test_role_profiles_cover_recognised_roles(self):
        recognised_roles = {
            "meet_and_greet",
            "president",
            "humorist",
            "toastmaster",
            "timer",
            "grammarian",
            "listener",
            "ah_counter",
            "camera",
            "speaker",
            "table_topics_master",
            "general_evaluator",
            "evaluator",
        }

        self.assertEqual(
            {profile.role_key for profile in ROLE_PROFILES},
            recognised_roles,
        )
