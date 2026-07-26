import csv
import glob
import os
import re
import sys
import textwrap
from datetime import datetime
from pathlib import Path

RAW_DATA = Path("data/raw")
RAW_MEMBERS_DIR = RAW_DATA / "Mitglieder"
PROCESSED_DATA = Path("data/processed")
MEMBERS_CSV_PATH = PROCESSED_DATA / "members.csv"
MEMBER_EXPORT_DATE_RE = re.compile(r"Mitgliederliste_(\d{8})\.html$")

os.makedirs(PROCESSED_DATA, exist_ok=True)


def print_help() -> None:
    print("Toastmasters VPE Assistant")
    print("")
    print("Usage:")
    print("  python main.py [command] [arguments]")
    print("")
    print("Commands:")
    print("  /help, help            Show all available commands")
    print("  run                    Parse raw data and write processed CSV files")
    print("  /stats <member name>   Show role stats for a member")
    print("  /inactivity            Rank members by inactivity")
    print("  /radar                 List members with suggested contact reasons")
    print("  /focus                 Show top outreach priorities")
    print("  /recommendations       Suggest members for key meeting roles")
    print("")
    print("Notes:")
    print("  - Running without a command is the same as `run`.")
    print("  - Slash-prefixed commands work in the terminal as shortcuts.")


def _latest_members_export_path() -> Path | None:
    exports = list(RAW_MEMBERS_DIR.glob("*.html"))
    if not exports:
        return None

    def sort_key(path: Path) -> tuple[datetime, str]:
        match = MEMBER_EXPORT_DATE_RE.search(path.name)
        if match is None:
            return datetime.min, path.name
        return datetime.strptime(match.group(1), "%d%m%Y"), path.name

    return max(exports, key=sort_key)


def _load_members_from_csv():
    from src.toastmasters_vpe.models import Member

    if not MEMBERS_CSV_PATH.exists():
        return []

    members: list[Member] = []
    with open(MEMBERS_CSV_PATH, newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        for row in reader:
            name = (row.get("name") or "").strip()
            if not name:
                continue
            members.append(Member(name=name, status=(row.get("status") or "Active Member").strip()))
    return members


def _load_members():
    from src.toastmasters_vpe.parser import parse_members_list

    members = _load_members_from_csv()
    if members:
        return members

    latest_export = _latest_members_export_path()
    if latest_export is None:
        return []

    return parse_members_list(str(latest_export))


def _write_members_csv(members) -> None:
    with open(MEMBERS_CSV_PATH, "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["id", "name", "status"])
        for member in members:
            writer.writerow([member.id, member.name, member.status])


def _compare_members(current_members, latest_members):
    current_by_name = {member.name: member for member in current_members}
    latest_by_name = {member.name: member for member in latest_members}

    added = sorted(name for name in latest_by_name if name not in current_by_name)
    removed = sorted(name for name in current_by_name if name not in latest_by_name)
    status_changes = sorted(
        (
            name,
            current_by_name[name].status,
            latest_by_name[name].status,
        )
        for name in latest_by_name
        if name in current_by_name and current_by_name[name].status != latest_by_name[name].status
    )
    return added, removed, status_changes


def sync_members_from_latest_export():
    from src.toastmasters_vpe.parser import parse_members_list

    latest_export = _latest_members_export_path()
    if latest_export is None:
        print("Keine Mitgliederliste in data/raw/Mitglieder gefunden.")
        return []

    latest_members = parse_members_list(str(latest_export))
    if not latest_members:
        print(f"Keine Mitglieder in {latest_export} gefunden.")
        return []

    current_members = _load_members_from_csv()
    added, removed, status_changes = _compare_members(current_members, latest_members)

    print(f"-> Prüfe {latest_export.name} gegen {MEMBERS_CSV_PATH}")

    if current_members and not added and not removed and not status_changes:
        print("-> members.csv ist bereits aktuell")
        return latest_members

    _write_members_csv(latest_members)
    print(
        f"-> {len(latest_members)} Mitglieder in {MEMBERS_CSV_PATH} gespeichert "
        f"(+{len(added)} / -{len(removed)} / ~{len(status_changes)})"
    )
    return latest_members


def _load_data():
    from src.toastmasters_vpe.models import Meeting, RoleEntry
    from src.toastmasters_vpe.parser import parse_roles
    from src.toastmasters_vpe.roles import ROLE_MAP
    from src.toastmasters_vpe.stats import build_member_stats

    all_entries: list[RoleEntry] = []
    seen: set[str] = set()

    for file in glob.glob(f"{RAW_DATA}/*Rollen nach Treffen*.html"):
        with open(file, "r", encoding="utf-8") as f:
            parsed_rows = parse_roles(f.read())

        if not parsed_rows:
            continue

        for row in parsed_rows:
            role_key = ROLE_MAP.get(row["Rolle"])
            if role_key is None:
                continue
            fingerprint = f"{row['Datum']}|{row['Rolle']}|{row['Mitglied']}"
            if fingerprint in seen:
                continue
            all_entries.append(RoleEntry(
                date=row["Datum"],
                role=row["Rolle"],
                role_key=role_key,
                member_name=row["Mitglied"],
            ))
            seen.add(fingerprint)

    meetings: dict[str, Meeting] = {}
    for entry in all_entries:
        if entry.date not in meetings:
            meetings[entry.date] = Meeting(date=entry.date)
        meetings[entry.date].add_role(entry)

    members = _load_members()

    all_member_stats = build_member_stats(members, all_entries)

    return all_entries, meetings, members, all_member_stats


def main():
    print("--- Starte Parser-Prozess (Duplikat-geschützt) ---")
    sync_members_from_latest_export()
    all_entries, meetings, members, all_member_stats = _load_data()

    if all_entries:
        output_path = f"{PROCESSED_DATA}/roles.csv"
        with open(output_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["id", "date", "role", "role_key", "member"])
            for entry in all_entries:
                writer.writerow([entry.id, entry.date, entry.role, entry.role_key, entry.member_name])
        print(f"-> {len(all_entries)} unique role entries saved to {output_path}")
        print(f"-> {len(meetings)} meetings, {len(all_member_stats)} members with stats")
    else:
        print("Keine Rollendaten gefunden.")


def show_stats(name: str):
    _, _, _, all_member_stats = _load_data()

    match = next((s for s in all_member_stats if s.member.name.lower() == name.lower()), None)
    if match is None:
        print(f"Member '{name}' not found.")
        sys.exit(1)

    ms = match
    print(f"Stats for {ms.member.name}")
    print(f"  Speeches:    {ms.count('speaker')}")
    print(f"  Evaluations: {ms.count('evaluator')}")
    print(f"  TT Master:   {ms.count('table_topics_master')}")
    print(f"  Last seen:   {ms.last_seen()}")
    print(f"  Days since:  {ms.days_since_last_role()}")
    print(f"  Last 90 days: {ms.roles_last_days(90)} roles")
    print(f"  Total roles: {len(ms.role_entries)}")


def show_inactivity():
    from src.toastmasters_vpe.stats import inactivity_score

    _, _, _, all_member_stats = _load_data()

    ranked = sorted(
        (member_stats for member_stats in all_member_stats if member_stats.member.is_active),
        key=inactivity_score,
        reverse=True,
    )

    print("Most inactive members:")
    for i, ms in enumerate(ranked, 1):
        days = ms.days_since_last_role()
        label = f"{days} days" if days is not None else "never seen"
        print(f"  {i}. {ms.member.name} – {label}")


def show_radar(top: int | None = None):
    from src.toastmasters_vpe.radar import build_contact_radar

    _, _, _, all_member_stats = _load_data()
    contacts = build_contact_radar(all_member_stats)

    if top is not None:
        print("Top outreach priorities:")
        for index, contact in enumerate(contacts[:top], 1):
            print(f"{index}. {contact.member_name} — {contact.category} ({contact.focus_reason})")
        return

    print("=== Kontakt-Radar ===")
    if not contacts:
        print("")
        print("Keine Kontakte gefunden.")
        return

    category_order = [
        "Reaktivierung",
        "Rollenfokus",
        "Einstieg fördern",
        "Nächster Schritt",
        "Erfahrungsvielfalt fördern",
        "Wertschätzung",
    ]
    category_icons = {
        "Reaktivierung": "🔴",
        "Rollenfokus": "🟠",
        "Einstieg fördern": "🟡",
        "Nächster Schritt": "🟢",
        "Erfahrungsvielfalt fördern": "🟣",
        "Wertschätzung": "🔵",
    }

    grouped_contacts: dict[str, list] = {}
    for contact in contacts:
        grouped_contacts.setdefault(contact.category, []).append(contact)

    for category in category_order:
        category_contacts = grouped_contacts.get(category, [])
        if not category_contacts:
            continue

        print("")
        print(f"{category_icons[category]} {category} ({len(category_contacts)})")
        name_width = max(len(contact.member_name) for contact in category_contacts)
        for contact in category_contacts:
            print(f"  {contact.member_name.ljust(name_width)}  – {contact.display_reason}")


def _parse_top_count(args: list[str], default: int = 5) -> int:
    if not args:
        return default

    if len(args) == 2 and args[0] == "--top":
        try:
            top = int(args[1])
        except ValueError:
            print(f"Invalid top value: {args[1]}")
            sys.exit(1)
        if top <= 0:
            print(f"Invalid top value: {args[1]}")
            sys.exit(1)
        return top

    print("Usage: /radar [--top N] or /focus")
    sys.exit(1)


def show_recommendations():
    from src.toastmasters_vpe.recommendations import (
        ROLE_PROFILES,
        build_meeting_recommendations,
    )

    _, meetings, _, all_member_stats = _load_data()
    meeting_recommendations = build_meeting_recommendations(
        all_member_stats,
        meetings,
    )

    if not meeting_recommendations:
        print("No upcoming meetings found.")
        return

    print("\n" + "=" * 72)
    print("### EINLADUNGSEMPFEHLUNGEN FUER KOMMENDE CLUBABENDE ###")
    print("=" * 72)
    for meeting in meeting_recommendations:
        print("\n" + "-" * 72)
        print(f"### CLUBABEND: {meeting.meeting_date.strftime('%d.%m.%Y')} ###")
        print("-" * 72)
        if not meeting.role_recommendations:
            print("*** Alle beruecksichtigten Rollen sind besetzt. ***")
            continue
        for profile in ROLE_PROFILES:
            recommendations = meeting.role_recommendations.get(profile.role_key)
            if recommendations is None:
                continue
            print(f"\n*** {profile.label.upper()} ***")
            for index, recommendation in enumerate(recommendations, 1):
                print(f"  [{index}] {recommendation.member_name}")
                for line in textwrap.wrap(
                    recommendation.rationale,
                    width=88,
                ):
                    print(f"      {line}")
            if not recommendations:
                print("  Keine geeigneten Kandidat:innen gefunden.")


def dispatch(argv: list[str]) -> int:
    if not argv:
        main()
        return 0

    command = argv[0].lstrip("/").lower()

    if command in {"help", "h", "?"}:
        print_help()
        return 0

    if command == "run":
        main()
        return 0

    if command == "stats":
        if len(argv) < 2:
            print("Missing member name for stats command.")
            print("")
            print_help()
            return 1
        show_stats(" ".join(argv[1:]))
        return 0

    if command == "inactivity":
        show_inactivity()
        return 0

    if command == "radar":
        if len(argv) > 1:
            show_radar(top=_parse_top_count(argv[1:]))
            return 0
        show_radar()
        return 0

    if command == "focus":
        show_radar(top=_parse_top_count(argv[1:]))
        return 0

    if command in {"recommendations", "recommend", "recs"}:
        show_recommendations()
        return 0

    print(f"Unknown command: {argv[0]}")
    print("")
    print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(dispatch(sys.argv[1:]))
