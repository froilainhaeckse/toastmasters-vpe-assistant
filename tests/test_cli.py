import csv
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
        self.assertIn("/recommendations", output)

    def test_default_command_runs_main_pipeline(self):
        with patch.object(cli, "main") as run_main:
            exit_code = cli.dispatch([])

        self.assertEqual(exit_code, 0)
        run_main.assert_called_once_with()

    def test_stats_command_joins_member_name(self):
        with patch.object(cli, "show_stats") as show_stats:
            exit_code = cli.dispatch(["/stats", "Ada", "Lovelace"])

        self.assertEqual(exit_code, 0)
        show_stats.assert_called_once_with("Ada Lovelace")

    def test_unknown_command_prints_help_and_fails(self):
        buffer = StringIO()

        with redirect_stdout(buffer):
            exit_code = cli.dispatch(["/unknown"])

        output = buffer.getvalue()
        self.assertEqual(exit_code, 1)
        self.assertIn("Unknown command: /unknown", output)
        self.assertIn("Commands:", output)

    def test_inactivity_command_runs_without_pandas_installed(self):
        with patch.object(cli, "show_inactivity") as show_inactivity:
            exit_code = cli.dispatch(["/inactivity"])

        self.assertEqual(exit_code, 0)
        show_inactivity.assert_called_once_with()

    def test_recommendations_command_dispatches(self):
        with patch.object(cli, "show_recommendations") as show_recommendations:
            exit_code = cli.dispatch(["/recommendations"])

        self.assertEqual(exit_code, 0)
        show_recommendations.assert_called_once_with()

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
                        "member_name": "Anna",
                        "category": "Reaktivierung",
                        "focus_reason": "153 Tage seit letzter Rede",
                    },
                )(),
                type(
                    "Contact",
                    (),
                    {
                        "member_name": "Hasan",
                        "category": "Nächster Schritt",
                        "focus_reason": "erste Rede vor 74 Tagen, keine Evaluation",
                    },
                )(),
            ],
        ), redirect_stdout(buffer):
            cli.show_radar(top=2)

        output = buffer.getvalue()
        self.assertIn("Top outreach priorities:", output)
        self.assertIn("1. Anna — Reaktivierung (153 Tage seit letzter Rede)", output)
        self.assertIn("2. Hasan — Nächster Schritt (erste Rede vor 74 Tagen, keine Evaluation)", output)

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
                        "member_name": "Markus Vogel",
                        "category": "Reaktivierung",
                        "display_reason": "letzte Rede 22.07.2025 (1 Rede)",
                    },
                )(),
                type(
                    "Contact",
                    (),
                    {
                        "member_name": "Ralf Haase",
                        "category": "Reaktivierung",
                        "display_reason": "letzte Rede 23.09.2025 (3 Reden)",
                    },
                )(),
                type(
                    "Contact",
                    (),
                    {
                        "member_name": "Mark Palkow",
                        "category": "Rollenfokus",
                        "display_reason": "23 Rollen, noch keine Rede",
                    },
                )(),
                type(
                    "Contact",
                    (),
                    {
                        "member_name": "Maria Kontny",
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
        self.assertIn("Markus Vogel", output)
        self.assertIn("letzte Rede 22.07.2025 (1 Rede)", output)
        self.assertIn("Mark Palkow", output)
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
                    ("Ada Lovelace", "Inactive Member"),
                ],
            )
            self._write_members_export(
                raw_members_dir / "Toastmasters - easySPEAK Europe - Berliner Redekünstler __ Mitgliederliste_09072026.html",
                [
                    ("Ada Lovelace", "Active Member"),
                    ("Grace Hopper", "Active Member"),
                ],
            )

            members_csv_path = processed_dir / "members.csv"
            with open(members_csv_path, "w", newline="", encoding="utf-8") as file:
                writer = csv.writer(file)
                writer.writerow(["id", "name", "status"])
                writer.writerow(["1", "Ada Lovelace", "Inactive Member"])

            buffer = StringIO()
            with patch.object(cli, "RAW_MEMBERS_DIR", raw_members_dir), patch.object(
                cli,
                "MEMBERS_CSV_PATH",
                members_csv_path,
            ), redirect_stdout(buffer):
                members = cli.sync_members_from_latest_export()

            output = buffer.getvalue()
            self.assertEqual([member.name for member in members], ["Ada Lovelace", "Grace Hopper"])
            self.assertIn("Mitgliederliste_09072026.html", output)
            self.assertIn("(+1 / -0 / ~1)", output)

            with open(members_csv_path, newline="", encoding="utf-8") as file:
                rows = list(csv.DictReader(file))

            self.assertEqual(
                rows,
                [
                    {
                        "id": rows[0]["id"],
                        "name": "Ada Lovelace",
                        "status": "Active Member",
                    },
                    {
                        "id": rows[1]["id"],
                        "name": "Grace Hopper",
                        "status": "Active Member",
                    },
                ],
            )

    @staticmethod
    def _write_members_export(path: Path, members: list[tuple[str, str]]) -> None:
        sections = []
        for index, (name, status) in enumerate(members, start=1):
            status_label = "Inactive" if status == "Inactive Member" else "Active"
            sections.append(
                f'<a href="profile?mode=viewprofile&id={index}">{name}</a>'
                f'<span id="email_status_{index}">{status_label}</span>'
            )
        path.write_text("".join(sections), encoding="utf-8")
