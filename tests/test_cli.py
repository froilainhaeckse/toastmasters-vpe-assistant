import csv
from datetime import date
from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import main as cli
from src.toastmasters_vpe.models import Member, RoleEntry
from src.toastmasters_vpe.stats import build_member_stats


class DispatchTests(unittest.TestCase):
    def test_help_command_lists_available_commands(self):
        buffer = StringIO()

        with redirect_stdout(buffer):
            exit_code = cli.dispatch(["/help"])

        output = buffer.getvalue()
        self.assertEqual(exit_code, 0)
        self.assertIn("/help, help", output)
        self.assertIn("/stats [member name]", output)
        self.assertIn("/inactivity", output)
        self.assertIn("/radar", output)
        self.assertIn("/focus", output)
        self.assertIn("/newcomers", output)
        self.assertIn("/development", output)
        self.assertIn("/recommendations", output)
        self.assertIn("/coverage", output)

    def test_default_command_runs_main_pipeline(self):
        with patch.object(cli, "main") as run_main:
            exit_code = cli.dispatch([])

        self.assertEqual(exit_code, 0)
        run_main.assert_called_once_with()

    def test_stats_command_joins_member_name(self):
        with patch.object(cli, "show_stats", return_value=0) as show_stats:
            exit_code = cli.dispatch(["/stats", "Sample", "Member", "Alpha"])

        self.assertEqual(exit_code, 0)
        show_stats.assert_called_once_with("Sample Member Alpha")

    def test_stats_command_without_name_shows_overview(self):
        with patch.object(cli, "show_stats", return_value=0) as show_stats:
            exit_code = cli.dispatch(["/stats"])

        self.assertEqual(exit_code, 0)
        show_stats.assert_called_once_with(None)

    def test_stats_command_accepts_role_argument(self):
        with patch.object(cli, "show_stats", return_value=0) as show_stats:
            exit_code = cli.dispatch(["/stats", "--role", "toastmaster"])

        self.assertEqual(exit_code, 0)
        show_stats.assert_called_once_with(role="toastmaster")

    def test_unknown_command_prints_help_and_fails(self):
        buffer = StringIO()

        with redirect_stdout(buffer):
            exit_code = cli.dispatch(["/unknown"])

        output = buffer.getvalue()
        self.assertEqual(exit_code, 1)
        self.assertIn("Unknown command: /unknown", output)
        self.assertIn("Commands:", output)

    def test_stats_shows_member_development_dates(self):
        member = Member(name="Sample Member", join_date=date(2026, 1, 1))
        entries = [
            RoleEntry("2026-02-01", "Speaker", "speaker", "Sample Member"),
            RoleEntry("2026-03-01", "Evaluator", "evaluator", "Sample Member"),
            RoleEntry("2026-04-01", "TT Master", "table_topics_master", "Sample Member"),
            RoleEntry("2026-05-01", "Toastmaster", "toastmaster", "Sample Member"),
        ]
        stats = build_member_stats(members=[member], role_entries=entries, as_of_date=date(2026, 9, 2))
        buffer = StringIO()

        with patch.object(cli, "_load_data", return_value=(entries, {}, [member], stats)), redirect_stdout(buffer):
            cli.show_stats("Sample Member")

        output = buffer.getvalue()
        self.assertIn("Entry date:       01.01.2026", output)
        self.assertIn("First speech:     01.02.2026", output)
        self.assertIn("First evaluation: 01.03.2026", output)
        self.assertIn("TT Master:        01.04.2026", output)
        self.assertIn("Toastmaster:      01.05.2026", output)
        self.assertIn("Last recorded role: 01.05.2026", output)

    def test_stats_shows_upcoming_roles_in_chronological_order(self):
        member = Member(name="Planned Member")
        entries = [
            RoleEntry("2026-09-20", "Speaker", "speaker", "Planned Member"),
            RoleEntry("2026-10-10", "Toastmaster", "toastmaster", "Planned Member"),
            RoleEntry("2026-09-15", "Evaluator", "evaluator", "Planned Member"),
        ]
        stats = build_member_stats(
            [member],
            entries,
            as_of_date=date(2026, 9, 2),
        )
        buffer = StringIO()

        with patch.object(
            cli,
            "_load_data",
            return_value=(entries, {}, [member], stats),
        ), redirect_stdout(buffer):
            cli.show_stats("Planned Member")

        output = buffer.getvalue()
        self.assertIn("Upcoming roles:", output)
        self.assertLess(output.index("15.09.2026  Evaluator"), output.index("20.09.2026  Speaker"))
        self.assertLess(output.index("20.09.2026  Speaker"), output.index("10.10.2026  Toastmaster"))
        self.assertIn("First speech:     Planned (20.09.2026)", output)
        self.assertIn("Total roles: 0", output)

    def test_stats_preserves_historical_milestone_when_same_role_is_upcoming(self):
        member = Member(name="Experienced Member")
        entries = [
            RoleEntry("2026-01-10", "Evaluator", "evaluator", "Experienced Member"),
            RoleEntry("2026-10-10", "Evaluator", "evaluator", "Experienced Member"),
        ]
        stats = build_member_stats(
            [member],
            entries,
            as_of_date=date(2026, 9, 2),
        )
        buffer = StringIO()

        with patch.object(
            cli,
            "_load_data",
            return_value=(entries, {}, [member], stats),
        ), redirect_stdout(buffer):
            cli.show_stats("Experienced Member")

        output = buffer.getvalue()
        self.assertIn("First evaluation: 10.01.2026", output)
        self.assertIn("10.10.2026  Evaluator", output)
        self.assertIn("Total roles: 1", output)

    def test_stats_marks_unrecorded_milestones_and_empty_upcoming_roles(self):
        member = Member(name="No History")
        stats = build_member_stats(
            [member],
            [],
            as_of_date=date(2026, 9, 2),
        )
        buffer = StringIO()

        with patch.object(
            cli,
            "_load_data",
            return_value=([], {}, [member], stats),
        ), redirect_stdout(buffer):
            cli.show_stats("No History")

        output = buffer.getvalue()
        self.assertIn("Last recorded role: offen", output)
        self.assertIn("First speech:     Not recorded", output)
        self.assertIn("First evaluation: Not recorded", output)
        self.assertIn("Upcoming roles:", output)
        self.assertIn("No upcoming roles recorded.", output)

    def test_stats_overview_includes_active_members_and_separates_future_roles(self):
        members = [
            Member(name="Zed No History"),
            Member(name="Ada Active", join_date=date(2026, 1, 1)),
            Member(name="Former Member", status="Inactive Member"),
        ]
        entries = [
            RoleEntry("2026-08-01", "Speaker", "speaker", "Ada Active"),
            RoleEntry("2026-09-15", "Speaker", "speaker", "Ada Active"),
        ]
        stats = build_member_stats(
            members,
            entries,
            as_of_date=date(2026, 9, 2),
        )
        buffer = StringIO()

        with patch.object(
            cli,
            "_load_data",
            return_value=(entries, {}, members, stats),
        ), redirect_stdout(buffer):
            exit_code = cli.show_stats()

        output = buffer.getvalue()
        self.assertEqual(exit_code, 0)
        self.assertIn("Members included: 2", output)
        self.assertLess(output.index("Ada Active"), output.index("Zed No History"))
        self.assertIn("Ada Active", output)
        self.assertIn("Zed No History", output)
        self.assertNotIn("Former Member", output)
        self.assertIn("01.01.2026", output)
        self.assertIn("Upcoming", output)
        self.assertIn("Ada Active", output)

    def test_stats_role_overview_shows_history_upcoming_and_active_members(self):
        members = [
            Member(name="Zulu No History"),
            Member(name="Alpha Experienced"),
            Member(name="Beta Upcoming Only"),
            Member(name="Former Member", status="Inactive Member"),
        ]
        entries = [
            RoleEntry("2026-01-01", "Toastmaster", "toastmaster", "Alpha Experienced"),
            RoleEntry("2026-06-01", "Toastmaster", "toastmaster", "Alpha Experienced"),
            RoleEntry("2026-09-20", "Toastmaster", "toastmaster", "Alpha Experienced"),
            RoleEntry("2026-09-15", "Toastmaster", "toastmaster", "Beta Upcoming Only"),
            RoleEntry("2026-10-01", "Toastmaster", "toastmaster", "Beta Upcoming Only"),
            RoleEntry("2026-02-01", "Speaker", "speaker", "Zulu No History"),
            RoleEntry("2026-01-01", "Toastmaster", "toastmaster", "Former Member"),
        ]
        stats = build_member_stats(
            members,
            entries,
            as_of_date=date(2026, 9, 2),
        )
        buffer = StringIO()

        with patch.object(
            cli,
            "_load_data",
            return_value=(entries, {}, members, stats),
        ), redirect_stdout(buffer):
            exit_code = cli.show_stats(role="toastmaster")

        output = buffer.getvalue()
        self.assertEqual(exit_code, 0)
        self.assertIn("=== Role statistics: toastmaster ===", output)
        self.assertIn("Members included: 3", output)
        self.assertLess(output.index("Alpha Experienced"), output.index("Beta Upcoming Only"))
        self.assertLess(output.index("Beta Upcoming Only"), output.index("Zulu No History"))
        self.assertRegex(output, r"Alpha Experienced\s+2\s+01\.06\.2026")
        self.assertRegex(output, r"Alpha Experienced\s+2\s+01\.06\.2026\s+93")
        self.assertIn("20.09.2026", output)
        self.assertRegex(output, r"Beta Upcoming Only\s+0\s+—\s+—\s+15\.09\.2026")
        self.assertNotIn("Former Member", output)

    def test_stats_role_overview_rejects_invalid_role_and_lists_canonical_keys(self):
        buffer = StringIO()
        with patch.object(cli, "_load_data") as load_data, redirect_stdout(buffer):
            exit_code = cli.show_stats(role="not_a_role")

        self.assertEqual(exit_code, 1)
        load_data.assert_not_called()
        output = buffer.getvalue()
        self.assertIn("Invalid role 'not_a_role'.", output)
        self.assertIn("table_topics_master", output)
        self.assertIn("toastmaster", output)

    def test_stats_partial_first_name_matching_shows_single_member_details(self):
        member = Member(name="Anna Müller")
        stats = build_member_stats([member], [], as_of_date=date(2026, 9, 2))
        buffer = StringIO()

        with patch.object(
            cli,
            "_load_data",
            return_value=([], {}, [member], stats),
        ), redirect_stdout(buffer):
            exit_code = cli.show_stats("anna")

        self.assertEqual(exit_code, 0)
        self.assertIn("Stats for Anna Müller", buffer.getvalue())

    def test_stats_partial_last_name_matching_is_case_insensitive(self):
        member = Member(name="Anna Müller")
        stats = build_member_stats([member], [], as_of_date=date(2026, 9, 2))
        buffer = StringIO()

        with patch.object(
            cli,
            "_load_data",
            return_value=([], {}, [member], stats),
        ), redirect_stdout(buffer):
            exit_code = cli.show_stats("MÜLL")

        self.assertEqual(exit_code, 0)
        self.assertIn("Stats for Anna Müller", buffer.getvalue())

    def test_stats_multiple_partial_matches_show_compact_overview(self):
        members = [Member(name="Anna Müller"), Member(name="Anna Schmidt")]
        stats = build_member_stats(members, [], as_of_date=date(2026, 9, 2))
        buffer = StringIO()

        with patch.object(
            cli,
            "_load_data",
            return_value=([], {}, members, stats),
        ), redirect_stdout(buffer):
            exit_code = cli.show_stats("anna")

        output = buffer.getvalue()
        self.assertEqual(exit_code, 0)
        self.assertIn("Members included: 2", output)
        self.assertIn("Anna Müller", output)
        self.assertIn("Anna Schmidt", output)

    def test_stats_no_match_is_helpful(self):
        member = Member(name="Anna Müller")
        stats = build_member_stats([member], [], as_of_date=date(2026, 9, 2))
        buffer = StringIO()

        with patch.object(
            cli,
            "_load_data",
            return_value=([], {}, [member], stats),
        ), redirect_stdout(buffer):
            exit_code = cli.show_stats("Nobody")

        self.assertEqual(exit_code, 1)
        self.assertIn("No members found matching 'Nobody'.", buffer.getvalue())

    def test_inactivity_command_runs_without_pandas_installed(self):
        with patch.object(cli, "show_inactivity") as show_inactivity:
            exit_code = cli.dispatch(["/inactivity"])

        self.assertEqual(exit_code, 0)
        show_inactivity.assert_called_once_with()

    def test_development_command_dispatches(self):
        with patch.object(cli, "show_development") as show_development:
            exit_code = cli.dispatch(["/development"])

        self.assertEqual(exit_code, 0)
        show_development.assert_called_once_with()

    def test_newcomers_command_dispatches(self):
        with patch.object(cli, "show_newcomers") as show_newcomers:
            exit_code = cli.dispatch(["/newcomers"])

        self.assertEqual(exit_code, 0)
        show_newcomers.assert_called_once_with()

    def test_recommendations_command_dispatches(self):
        with patch.object(cli, "show_recommendations") as show_recommendations:
            exit_code = cli.dispatch(["/recommendations"])

        self.assertEqual(exit_code, 0)
        show_recommendations.assert_called_once_with([])

    def test_recommendations_command_forwards_filters(self):
        with patch.object(cli, "show_recommendations") as show_recommendations:
            exit_code = cli.dispatch(
                [
                    "/recommendations",
                    "--date",
                    "2026-12-20",
                    "--role",
                    "evaluator",
                    "--include-supporting",
                    "--all",
                ]
            )

        self.assertEqual(exit_code, 0)
        show_recommendations.assert_called_once_with(
            ["--date", "2026-12-20", "--role", "evaluator", "--include-supporting", "--all"]
        )

    def test_recommendations_default_limits_each_candidate_group(self):
        meeting = {
            "2026-12-20": type(
                "Meeting",
                (),
                {"date": "2026-12-20", "role_entries": []},
            )()
        }
        members = [Member(name=f"Candidate {index}") for index in range(7)]
        entries = [
            RoleEntry(
                date=f"2026-{index + 1:02d}-01",
                role="Evaluator",
                role_key="evaluator",
                member_name=f"Candidate {index}",
            )
            for index in range(7)
        ]
        stats = build_member_stats(members, entries, as_of_date=date(2026, 12, 6))
        buffer = StringIO()

        with patch.object(
            cli,
            "_load_data",
            return_value=(entries, meeting, members, stats),
        ), redirect_stdout(buffer):
            cli.show_recommendations(["--role", "evaluator"])

        output = buffer.getvalue()
        self.assertIn("... 2 additional candidates (use --all to show)", output)
        self.assertEqual(output.count("Candidate "), 5)

    def test_coverage_command_dispatches_date_arguments(self):
        with patch.object(cli, "show_coverage", return_value=0) as show_coverage:
            exit_code = cli.dispatch(
                ["/coverage", "--from", "2026-01-01", "--to", "2026-03-31"]
            )

        self.assertEqual(exit_code, 0)
        show_coverage.assert_called_once_with(
            ["--from", "2026-01-01", "--to", "2026-03-31"]
        )

    def test_radar_command_dispatches(self):
        with patch.object(cli, "show_radar") as show_radar:
            exit_code = cli.dispatch(["/radar"])

        self.assertEqual(exit_code, 0)
        show_radar.assert_called_once_with()

    def test_radar_top_mode_dispatches_with_requested_limit(self):
        with patch.object(cli, "show_radar") as show_radar:
            exit_code = cli.dispatch(["/radar", "--top", "3"])

        self.assertEqual(exit_code, 0)
        show_radar.assert_called_once_with(top=3)

    def test_focus_command_dispatches_with_default_limit(self):
        with patch.object(cli, "show_radar") as show_radar:
            exit_code = cli.dispatch(["/focus"])

        self.assertEqual(exit_code, 0)
        show_radar.assert_called_once_with(top=5)

    def test_inactivity_command_skips_former_members_marked_inactive(self):
        members = [
            Member(name="Active Person"),
            Member(name="Former Member", status="Inactive Member"),
        ]
        entries = [
            RoleEntry(
                date="2026-01-01",
                role="Speaker",
                role_key="speaker",
                member_name="Active Person",
            ),
            RoleEntry(
                date="2025-01-01",
                role="Speaker",
                role_key="speaker",
                member_name="Former Member",
            ),
        ]
        stats = build_member_stats(members, entries)
        buffer = StringIO()

        with patch.object(cli, "_load_data", return_value=(entries, {}, members, stats)), redirect_stdout(buffer):
            cli.show_inactivity()

        output = buffer.getvalue()
        self.assertIn("Active Person", output)
        self.assertNotIn("Former Member", output)

    def test_focus_mode_outputs_numbered_priorities(self):
        buffer = StringIO()

        with patch.object(
            cli,
            "_load_data",
            return_value=(
                [],
                {},
                [],
                [],
            ),
        ), patch(
            "src.toastmasters_vpe.radar.build_contact_radar",
            return_value=[
                type(
                    "Contact",
                    (),
                    {
                        "member_name": "Focus Member One",
                        "category": "Reaktivierung",
                        "focus_reason": "153 Tage seit letzter Rede",
                    },
                )(),
                type(
                    "Contact",
                    (),
                    {
                        "member_name": "Focus Member Two",
                        "category": "Nächster Schritt",
                        "focus_reason": "erste Rede vor 74 Tagen, keine Evaluation",
                    },
                )(),
            ],
        ), redirect_stdout(buffer):
            cli.show_radar(top=2)

        output = buffer.getvalue()
        self.assertIn("Top outreach priorities:", output)
        self.assertIn("1. Focus Member One — Reaktivierung (153 Tage seit letzter Rede)", output)
        self.assertIn("2. Focus Member Two — Nächster Schritt (erste Rede vor 74 Tagen, keine Evaluation)", output)

    def test_radar_outputs_grouped_sections_by_category(self):
        buffer = StringIO()

        with patch.object(
            cli,
            "_load_data",
            return_value=(
                [],
                {},
                [],
                [],
            ),
        ), patch(
            "src.toastmasters_vpe.radar.build_contact_radar",
            return_value=[
                type(
                    "Contact",
                    (),
                    {
                        "member_name": "Test Member One",
                        "category": "Reaktivierung",
                        "display_reason": "letzte Rede 22.07.2025 (1 Rede)",
                    },
                )(),
                type(
                    "Contact",
                    (),
                    {
                        "member_name": "Test Member Two",
                        "category": "Reaktivierung",
                        "display_reason": "letzte Rede 23.09.2025 (3 Reden)",
                    },
                )(),
                type(
                    "Contact",
                    (),
                    {
                        "member_name": "Test Member Three",
                        "category": "Rollenfokus",
                        "display_reason": "23 Rollen, noch keine Rede",
                    },
                )(),
                type(
                    "Contact",
                    (),
                    {
                        "member_name": "Test Member Four",
                        "category": "Wertschätzung",
                        "display_reason": "3 Treffen, 5 Rollen in 60 Tagen",
                    },
                )(),
            ],
        ), redirect_stdout(buffer):
            cli.show_radar()

        output = buffer.getvalue()
        self.assertIn("=== Kontakt-Radar ===", output)
        self.assertIn("🔴 Reaktivierung (2)", output)
        self.assertIn("🟠 Rollenfokus (1)", output)
        self.assertIn("🔵 Wertschätzung (1)", output)
        self.assertIn("Test Member One", output)
        self.assertIn("letzte Rede 22.07.2025 (1 Rede)", output)
        self.assertIn("Test Member Three", output)
        self.assertIn("23 Rollen, noch keine Rede", output)

    def test_run_command_executes_member_sync_as_part_of_pipeline(self):
        with patch.object(cli, "sync_members_from_latest_export") as sync_members, patch.object(
            cli,
            "_load_data",
            return_value=([], {}, [], []),
        ):
            cli.main()

        sync_members.assert_called_once_with()

    def test_sync_members_uses_latest_mitgliederliste_and_updates_members_csv(self):
        with TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            raw_members_dir = root / "data" / "raw" / "Mitglieder"
            processed_dir = root / "data" / "processed"
            raw_members_dir.mkdir(parents=True)
            processed_dir.mkdir(parents=True)

            self._write_members_export(
                raw_members_dir / "club __ Mitgliederliste_01072026.html",
                [
                    ("Sample Member Alpha", "Inactive Member"),
                ],
            )
            self._write_members_export(
                raw_members_dir / "club __ Mitgliederliste_09072026.html",
                [
                    ("Sample Member Alpha", "Active Member"),
                    ("Sample Member Beta", "Active Member"),
                ],
            )

            members_csv_path = processed_dir / "members.csv"
            with open(members_csv_path, "w", newline="", encoding="utf-8") as file:
                writer = csv.writer(file)
                writer.writerow(["id", "name", "status"])
                writer.writerow(["1", "Sample Member Alpha", "Inactive Member"])

            buffer = StringIO()
            with patch.object(cli, "RAW_DATA", raw_members_dir.parent), patch.object(
                cli, "RAW_MEMBERS_DIR", raw_members_dir
            ), patch.object(cli, "MEMBERS_CSV_PATH", members_csv_path), redirect_stdout(buffer):
                members = cli.sync_members_from_latest_export()

            output = buffer.getvalue()
            self.assertEqual([member.name for member in members], ["Sample Member Alpha", "Sample Member Beta"])
            self.assertIn("Mitgliederliste_09072026.html", output)
            self.assertIn("(+1 / -0 / ~1)", output)

            with open(members_csv_path, newline="", encoding="utf-8") as file:
                rows = list(csv.DictReader(file))

            self.assertEqual(
                rows,
                [
                    {
                        "id": rows[0]["id"],
                        "name": "Sample Member Alpha",
                        "status": "Active Member",
                        "join_date": "",
                        "easy_speak_id": "1",
                    },
                    {
                        "id": rows[1]["id"],
                        "name": "Sample Member Beta",
                        "status": "Active Member",
                        "join_date": "",
                        "easy_speak_id": "2",
                    },
                ],
            )

    def test_identity_schema_migration_preserves_role_association(self):
        with TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            raw_data_dir = root / "data" / "raw"
            raw_members_dir = raw_data_dir / "Mitglieder"
            processed_dir = root / "data" / "processed"
            raw_members_dir.mkdir(parents=True)
            processed_dir.mkdir(parents=True)

            (raw_members_dir / "Mitgliederliste_06122026.html").write_text(
                '<a href="profile?mode=viewprofile&amp;u=42">2 Anna Example ✓</a>'
                '<span id="email_status_1">Active</span>',
                encoding="utf-8",
            )
            (raw_data_dir / "Mitgliederliste_Anmeldedatum.html").write_text(
                '<div id="email_l_column_s">Anmeldedatum</div>'
                '<a href="profile?mode=viewprofile&amp;u=42">Anna Example</a>'
                '<span id="email_status_1">Active</span>'
                '<td id="column_s_1"><span>01 Jan. 26</span></td>',
                encoding="utf-8",
            )
            (raw_data_dir / "Rollen nach Treffen.html").write_text(
                """
                <table class="forumline">
                  <tr><td>Name</td><td>01 Sep. 26</td><td>20 Dez. 26</td></tr>
                  <tr><td>Redner/-in</td>
                    <td><a href="profile?mode=viewprofile&amp;u=42">Anna Example √</a></td>
                    <td></td>
                  </tr>
                  <tr><td>Moderation</td>
                    <td></td>
                    <td><a href="profile?mode=viewprofile&amp;u=42">2 Anna Example</a></td>
                  </tr>
                </table>
                """,
                encoding="utf-8",
            )

            with open(processed_dir / "members.csv", "w", newline="", encoding="utf-8") as file:
                writer = csv.writer(file)
                writer.writerow(["id", "name", "status", "join_date"])
                writer.writerow(["legacy-id", "Anna Example", "Active Member", "2026-01-01"])

            with patch.object(cli, "RAW_DATA", raw_data_dir), patch.object(
                cli, "RAW_MEMBERS_DIR", raw_members_dir
            ), patch.object(
                cli, "MEMBERS_CSV_PATH", processed_dir / "members.csv"
            ):
                cli.sync_members_from_latest_export()
                entries, _, members, stats = cli._load_data()

            self.assertEqual(len(members), 1)
            self.assertEqual(len(entries), 2)
            self.assertEqual(len(stats[0].role_entries), 1)
            self.assertEqual(len(stats[0].upcoming_role_entries), 1)
            with open(processed_dir / "members.csv", newline="", encoding="utf-8") as file:
                self.assertIn("easy_speak_id", csv.DictReader(file).fieldnames)

    def test_sync_members_join_date_enrichment_never_adds_members(self):
        with TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            raw_data_dir = root / "data" / "raw"
            raw_members_dir = raw_data_dir / "Mitglieder"
            processed_dir = root / "data" / "processed"
            raw_members_dir.mkdir(parents=True)
            processed_dir.mkdir(parents=True)

            self._write_members_export(
                raw_members_dir / "club __ Mitgliederliste_09072026.html",
                [("Sample Member Alpha", "Active Member")],
            )
            self._write_members_export(
                raw_data_dir / "club __ Mitgliederliste_Anmeldedatum.html",
                [
                    ("Sample Member Alpha", "Active Member", "10 Dec. 15"),
                    ("Sample Member Beta", "Active Member", "01 Jan. 26"),
                ],
            )

            members_csv_path = processed_dir / "members.csv"
            with patch.object(cli, "RAW_DATA", raw_data_dir), patch.object(
                cli, "RAW_MEMBERS_DIR", raw_members_dir
            ), patch.object(cli, "MEMBERS_CSV_PATH", members_csv_path):
                members = cli.sync_members_from_latest_export()

            self.assertEqual([member.name for member in members], ["Sample Member Alpha"])
            self.assertEqual(str(members[0].join_date), "2015-12-10")

            with open(members_csv_path, newline="", encoding="utf-8") as file:
                rows = list(csv.DictReader(file))

            self.assertEqual(len(rows), 1)
            self.assertEqual(rows[0]["name"], "Sample Member Alpha")
            self.assertEqual(rows[0]["join_date"], "2015-12-10")

    def test_role_history_export_is_not_selected_as_membership_export(self):
        with TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            raw_members_dir = root / "data" / "raw" / "Mitglieder"
            raw_members_dir.mkdir(parents=True)

            self._write_members_export(
                raw_members_dir / "Mitgliederliste 06122026.html",
                [("Current Member", "Active Member")],
            )
            (raw_members_dir / "Rollen nach Treffen_4_06122026.html").write_text(
                '<a href="profile?mode=viewprofile&id=99">Guest Placeholder</a>',
                encoding="utf-8",
            )

            with patch.object(cli, "RAW_MEMBERS_DIR", raw_members_dir):
                self.assertEqual(
                    cli._latest_members_export_path().name,
                    "Mitgliederliste 06122026.html",
                )

    def test_missing_membership_export_fails_clearly(self):
        with TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            raw_members_dir = root / "data" / "raw" / "Mitglieder"
            processed_dir = root / "data" / "processed"
            raw_members_dir.mkdir(parents=True)
            processed_dir.mkdir(parents=True)
            members_csv = processed_dir / "members.csv"
            members_csv.write_text(
                "id,name,status,join_date,easy_speak_id\n"
                "1,Stale Member,Active Member,,1\n",
                encoding="utf-8",
            )

            with patch.object(cli, "RAW_MEMBERS_DIR", raw_members_dir), patch.object(
                cli, "MEMBERS_CSV_PATH", members_csv
            ):
                with self.assertRaisesRegex(ValueError, "Keine gültige aktuelle"):
                    cli._load_members()

    def test_invalid_membership_export_fails_instead_of_using_role_history(self):
        with TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            raw_members_dir = root / "data" / "raw" / "Mitglieder"
            raw_members_dir.mkdir(parents=True)
            (raw_members_dir / "Mitgliederliste 06122026.html").write_text(
                '<a href="profile?mode=viewprofile&id=99">Role Participant</a>',
                encoding="utf-8",
            )
            (raw_members_dir / "Rollen nach Treffen_06122026.html").write_text(
                '<a href="profile?mode=viewprofile&id=100">Guest</a>',
                encoding="utf-8",
            )

            with patch.object(cli, "RAW_MEMBERS_DIR", raw_members_dir):
                with self.assertRaisesRegex(ValueError, "Keine gültige aktuelle"):
                    cli._load_members()

    def test_contaminated_members_csv_is_rebuilt_and_repeat_is_stable(self):
        with TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            raw_members_dir = root / "data" / "raw" / "Mitglieder"
            processed_dir = root / "data" / "processed"
            raw_members_dir.mkdir(parents=True)
            processed_dir.mkdir(parents=True)
            self._write_members_export(
                raw_members_dir / "Mitgliederliste 06122026.html",
                [("Current Member", "Active Member")],
            )
            members_csv = processed_dir / "members.csv"
            members_csv.write_text(
                "id,name,status,join_date,easy_speak_id\n"
                "1,Current Member,Active Member,,1\n"
                "2,Guest Placeholder,Active Member,,2\n",
                encoding="utf-8",
            )

            with patch.object(cli, "RAW_DATA", raw_members_dir.parent), patch.object(
                cli, "RAW_MEMBERS_DIR", raw_members_dir
            ), patch.object(cli, "MEMBERS_CSV_PATH", members_csv):
                first = cli.sync_members_from_latest_export()
                first_csv = members_csv.read_text(encoding="utf-8")
                second = cli.sync_members_from_latest_export()
                second_csv = members_csv.read_text(encoding="utf-8")

            self.assertEqual([member.name for member in first], ["Current Member"])
            self.assertEqual([member.name for member in second], ["Current Member"])
            self.assertEqual(first_csv, second_csv)
            self.assertNotIn("Guest Placeholder", second_csv)

    def test_explicit_inactive_status_is_preserved(self):
        with TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            raw_members_dir = root / "data" / "raw" / "Mitglieder"
            processed_dir = root / "data" / "processed"
            raw_members_dir.mkdir(parents=True)
            processed_dir.mkdir(parents=True)
            self._write_members_export(
                raw_members_dir / "Mitgliederliste 06122026.html",
                [("Inactive Member", "Inactive Member")],
            )

            with patch.object(cli, "RAW_DATA", raw_members_dir.parent), patch.object(
                cli, "RAW_MEMBERS_DIR", raw_members_dir
            ), patch.object(cli, "MEMBERS_CSV_PATH", processed_dir / "members.csv"):
                members = cli.sync_members_from_latest_export()

            self.assertEqual(members[0].status, "Inactive Member")

    @staticmethod
    def _write_members_export(path: Path, members: list[tuple[str, str] | tuple[str, str, str]]) -> None:
        sections = []
        for index, member in enumerate(members, start=1):
            name, status, *join_date = member
            status_label = "Inactive" if status == "Inactive Member" else "Active"
            date_column = (
                '<div id="email_l_column_s">Anmeldedatum</div>'
                f'<td id="column_s_{index}"><span>{join_date[0]}</span></td>'
                if join_date
                else ""
            )
            sections.append(
                f'<a href="profile?mode=viewprofile&id={index}">{name}</a>'
                f'<span id="email_status_{index}">{status_label}</span>'
                f"{date_column}"
            )
        path.write_text("".join(sections), encoding="utf-8")
