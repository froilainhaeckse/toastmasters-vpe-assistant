from datetime import date, timedelta
import unittest

from src.toastmasters_vpe.models import Member, RoleEntry
from src.toastmasters_vpe.radar import build_contact_radar
from src.toastmasters_vpe.stats import build_member_stats


def role_entry(member_name: str, role_key: str, days_ago: int) -> RoleEntry:
    return RoleEntry(
        date=(date.today() - timedelta(days=days_ago)).isoformat(),
        role=role_key.replace("_", " ").title(),
        role_key=role_key,
        member_name=member_name,
    )


class RadarTests(unittest.TestCase):
    def test_build_contact_radar_assigns_requested_contact_categories(self):
        members = [
            Member(name="Reactivation Person"),
            Member(name="New Speaker"),
            Member(name="Role Specialist"),
            Member(name="Evaluator Candidate"),
            Member(name="TT Candidate"),
            Member(name="TMOD Candidate"),
            Member(name="Highly Active"),
            Member(name="Former Member", status="Inactive Member"),
        ]
        entries = [
            role_entry("Reactivation Person", "speaker", 150),
            role_entry("Role Specialist", "timer", 40),
            role_entry("Role Specialist", "grammarian", 15),
            role_entry("Evaluator Candidate", "speaker", 20),
            role_entry("TT Candidate", "speaker", 30),
            role_entry("TT Candidate", "evaluator", 20),
            role_entry("TMOD Candidate", "speaker", 35),
            role_entry("TMOD Candidate", "evaluator", 25),
            role_entry("TMOD Candidate", "table_topics_master", 15),
            role_entry("Highly Active", "speaker", 10),
            role_entry("Highly Active", "evaluator", 20),
            role_entry("Highly Active", "timer", 35),
            role_entry("Highly Active", "table_topics_master", 45),
            role_entry("Highly Active", "toastmaster", 50),
            role_entry("Former Member", "speaker", 300),
        ]

        stats = build_member_stats(members, entries)
        contacts = build_contact_radar(stats)

        self.assertEqual(
            [(contact.member_name, contact.category) for contact in contacts],
            [
                ("Reactivation Person", "Reaktivierung"),
                ("Role Specialist", "Rollenfokus"),
                ("New Speaker", "Einstieg fördern"),
                ("Evaluator Candidate", "Nächster Schritt"),
                ("TT Candidate", "Nächster Schritt"),
                ("TMOD Candidate", "Nächster Schritt"),
                ("Highly Active", "Wertschätzung"),
            ],
        )
        self.assertTrue(all(contact.member_name != "Former Member" for contact in contacts))

    def test_radar_reactivation_reason_mentions_last_speech(self):
        members = [Member(name="Reactivation Person")]
        entries = [role_entry("Reactivation Person", "speaker", 140)]

        stats = build_member_stats(members, entries)
        contacts = build_contact_radar(stats)

        self.assertEqual(contacts[0].category, "Reaktivierung")
        self.assertIn("letzte Rede am", contacts[0].reason)

    def test_radar_excludes_reactivation_for_members_with_upcoming_roles(self):
        members = [Member(name="Planned Speaker")]
        entries = [
            role_entry("Planned Speaker", "speaker", 140),
            role_entry("Planned Speaker", "speaker", -14),
        ]

        stats = build_member_stats(members, entries)
        contacts = build_contact_radar(stats)

        self.assertNotIn(
            ("Planned Speaker", "Reaktivierung"),
            [(contact.member_name, contact.category) for contact in contacts],
        )

    def test_radar_next_step_reasons_match_expected_milestones(self):
        members = [
            Member(name="Evaluator Candidate"),
            Member(name="TT Candidate"),
            Member(name="TMOD Candidate"),
        ]
        entries = [
            role_entry("Evaluator Candidate", "speaker", 20),
            role_entry("TT Candidate", "speaker", 30),
            role_entry("TT Candidate", "evaluator", 20),
            role_entry("TMOD Candidate", "speaker", 35),
            role_entry("TMOD Candidate", "evaluator", 25),
            role_entry("TMOD Candidate", "table_topics_master", 15),
        ]

        stats = build_member_stats(members, entries)
        contacts = {contact.member_name: contact for contact in build_contact_radar(stats)}

        self.assertIn("erste Evaluation", contacts["Evaluator Candidate"].reason)
        self.assertIn("Table Topics Master", contacts["TT Candidate"].reason)
        self.assertIn("Toastmaster des Abends", contacts["TMOD Candidate"].reason)

    def test_radar_orders_members_within_categories_by_priority(self):
        members = [
            Member(name="Reactivation High"),
            Member(name="Reactivation Low"),
            Member(name="Role Focus High"),
            Member(name="Role Focus Low"),
            Member(name="Newcomer High"),
            Member(name="Newcomer Low"),
            Member(name="Next Step High"),
            Member(name="Next Step Low"),
        ]
        entries = [
            role_entry("Reactivation High", "speaker", 220),
            role_entry("Reactivation Low", "speaker", 140),
            role_entry("Role Focus High", "timer", 70),
            role_entry("Role Focus High", "grammarian", 50),
            role_entry("Role Focus High", "ah_counter", 20),
            role_entry("Role Focus Low", "timer", 40),
            role_entry("Role Focus Low", "grammarian", 15),
            role_entry("Newcomer High", "timer", 80),
            role_entry("Next Step High", "speaker", 90),
            role_entry("Next Step Low", "speaker", 10),
        ]

        stats = build_member_stats(members, entries)
        contacts = build_contact_radar(stats)

        grouped_names = [(contact.member_name, contact.category) for contact in contacts]

        self.assertLess(
            grouped_names.index(("Reactivation High", "Reaktivierung")),
            grouped_names.index(("Reactivation Low", "Reaktivierung")),
        )
        self.assertLess(
            grouped_names.index(("Role Focus High", "Rollenfokus")),
            grouped_names.index(("Role Focus Low", "Rollenfokus")),
        )
        self.assertLess(
            grouped_names.index(("Newcomer High", "Einstieg fördern")),
            grouped_names.index(("Newcomer Low", "Einstieg fördern")),
        )
        self.assertLess(
            grouped_names.index(("Next Step High", "Nächster Schritt")),
            grouped_names.index(("Next Step Low", "Nächster Schritt")),
        )
