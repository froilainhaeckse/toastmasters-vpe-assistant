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
        self.assertIn("/stats <member name>", output)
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
        with patch.object(cli, "show_stats") as show_stats:
            exit_code = cli.dispatch(["/stats", "Sample", "Member", "Alpha"])

        self.assertEqual(exit_code, 0)
        show_stats.assert_called_once_with("Sample Member Alpha")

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
        self.assertIn("Entry date:  01.01.2026", output)
        self.assertIn("First speech: 01.02.2026", output)
        self.assertIn("First evaluation: 01.03.2026", output)
        self.assertIn("TT Master: 01.04.2026", output)
        self.assertIn("Toastmaster: 01.05.2026", output)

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
        show_recommendations.assert_called_once_with()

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
                raw_members_dir / "Toastmasters - easySPEAK Europe - Berliner Redekünstler __ Mitgliederliste_01072026.html",
                [
                    ("Sample Member Alpha", "Inactive Member"),
                ],
            )
            self._write_members_export(
                raw_members_dir / "Toastmasters - easySPEAK Europe - Berliner Redekünstler __ Mitgliederliste_09072026.html",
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
                    },
                    {
                        "id": rows[1]["id"],
                        "name": "Sample Member Beta",
                        "status": "Active Member",
                        "join_date": "",
                    },
                ],
            )

    def test_sync_members_merges_join_date_exports_and_adds_new_members(self):
        with TemporaryDirectory() as tmpdir:
            root = Path(tmpdir)
            raw_data_dir = root / "data" / "raw"
            raw_members_dir = raw_data_dir / "Mitglieder"
            processed_dir = root / "data" / "processed"
            raw_members_dir.mkdir(parents=True)
            processed_dir.mkdir(parents=True)

            self._write_members_export(
                raw_members_dir / "Toastmasters - easySPEAK Europe - Berliner Redekünstler __ Mitgliederliste_09072026.html",
                [("Sample Member Alpha", "Active Member")],
            )
            self._write_members_export(
                raw_data_dir / "Toastmasters - easySPEAK Europe - Berliner Redekünstler __ Mitgliederliste_Anmeldedatum.html",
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

            self.assertEqual([member.name for member in members], ["Sample Member Alpha", "Sample Member Beta"])
            self.assertEqual(str(members[0].join_date), "2015-12-10")
            self.assertEqual(str(members[1].join_date), "2026-01-01")

            with open(members_csv_path, newline="", encoding="utf-8") as file:
                rows = list(csv.DictReader(file))

            self.assertEqual(rows[1]["name"], "Sample Member Beta")
            self.assertEqual(rows[1]["join_date"], "2026-01-01")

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
