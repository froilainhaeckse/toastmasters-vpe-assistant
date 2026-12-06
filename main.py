import csv
import os
import re
import sys
import textwrap
from datetime import date, datetime
from pathlib import Path

RAW_DATA = Path("data/raw")
RAW_MEMBERS_DIR = RAW_DATA / "Mitglieder"
PROCESSED_DATA = Path("data/processed")
MEMBERS_CSV_PATH = PROCESSED_DATA / "members.csv"
MEMBER_EXPORT_DATE_RE = re.compile(r"Mitgliederliste(?:_| )(\d{8})\.html$")
EXPORT_DATE_RE = re.compile(r"(\d{8})\.html$")
JOIN_DATE_EXPORT_GLOB = "*Mitgliederliste*Anmeldedatum*.html"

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
    print("  /stats [member name]   Show member statistics")
    print("  /inactivity            Rank members by inactivity")
    print("  /radar                 List members with suggested contact reasons")
    print("  /focus                 Show top outreach priorities")
    print("  /newcomers             Show first-speech progress for new members")
    print("  /development           Show development overview for active members")
    print("  /recommendations       Suggest members for key meeting roles")
    print("  /coverage [arguments]  Check meeting coverage and missing role data")
    print("")
    print("Notes:")
    print("  - Running without a command is the same as `run`.")
    print("  - Slash-prefixed commands work in the terminal as shortcuts.")


def _latest_members_export_path() -> Path | None:
    exports = [
        path
        for path in RAW_MEMBERS_DIR.glob("*.html")
        if "mitgliederliste" in path.name.casefold()
        and "anmeldedatum" not in path.name.casefold()
    ]

    def sort_key(path: Path) -> tuple[datetime, str]:
        match = MEMBER_EXPORT_DATE_RE.search(path.name)
        if match is None:
            return datetime.min, path.name
        try:
            return datetime.strptime(match.group(1), "%d%m%Y"), path.name
        except ValueError:
            return datetime.min, path.name

    valid_exports = [
        path for path in exports
        if _is_valid_membership_export(path)
    ]
    return max(valid_exports, key=sort_key) if valid_exports else None


def _join_date_export_paths() -> list[Path]:
    exports = {
        path.resolve()
        for directory in (RAW_DATA, RAW_MEMBERS_DIR)
        for path in directory.glob(JOIN_DATE_EXPORT_GLOB)
    }
    return sorted(exports)


def _is_valid_membership_export(path: Path) -> bool:
    from src.toastmasters_vpe.parser import is_membership_export

    try:
        return is_membership_export(str(path))
    except OSError:
        return False


def _latest_join_date_export_path(
    current_membership_path: Path | None,
) -> Path | None:
    from src.toastmasters_vpe.parser import is_join_date_export

    current_date = None
    if current_membership_path is not None:
        match = MEMBER_EXPORT_DATE_RE.search(current_membership_path.name)
        if match:
            try:
                current_date = datetime.strptime(match.group(1), "%d%m%Y")
            except ValueError:
                pass

    candidates: list[tuple[datetime, str, Path]] = []
    for path in _join_date_export_paths():
        try:
            if not is_join_date_export(str(path)):
                continue
        except OSError:
            continue
        match = EXPORT_DATE_RE.search(path.name)
        export_date = (
            datetime.strptime(match.group(1), "%d%m%Y")
            if match
            else datetime.min
        )
        if current_date is None or export_date <= current_date:
            candidates.append((export_date, str(path), path))

    return max(candidates)[2] if candidates else None


def _load_members_from_csv():
    from src.toastmasters_vpe.models import Member
    from src.toastmasters_vpe.identity import consolidate_members

    if not MEMBERS_CSV_PATH.exists():
        return []

    members: list[Member] = []
    with open(MEMBERS_CSV_PATH, newline="", encoding="utf-8") as file:
        reader = csv.DictReader(file)
        for row in reader:
            name = (row.get("name") or "").strip()
            if not name:
                continue
            join_date = (row.get("join_date") or "").strip()
            members.append(
                Member(
                    name=name,
                    status=(row.get("status") or "Active Member").strip(),
                    join_date=datetime.strptime(join_date, "%Y-%m-%d").date()
                    if join_date
                    else None,
                    easy_speak_id=(row.get("easy_speak_id") or "").strip() or None,
                )
            )
    consolidated, _ = consolidate_members(members)
    return consolidated


def _members_csv_has_identity_schema() -> bool:
    if not MEMBERS_CSV_PATH.exists():
        return False
    with open(MEMBERS_CSV_PATH, newline="", encoding="utf-8") as file:
        return "easy_speak_id" in (csv.DictReader(file).fieldnames or [])


def _load_members_from_exports():
    from src.toastmasters_vpe.identity import consolidate_members
    from src.toastmasters_vpe.parser import parse_members_list

    latest_export = _latest_members_export_path()
    if latest_export is None:
        return []

    current_members, _ = consolidate_members(
        parse_members_list(str(latest_export))
    )
    join_date_export = _latest_join_date_export_path(latest_export)
    if join_date_export is None:
        return current_members

    join_date_members = parse_members_list(str(join_date_export))
    by_id = {
        member.easy_speak_id: member
        for member in join_date_members
        if member.easy_speak_id
    }
    by_name = {
        member.identity_key: member
        for member in join_date_members
    }
    enriched = []
    for member in current_members:
        join_member = (
            by_id.get(member.easy_speak_id)
            if member.easy_speak_id
            else None
        ) or by_name.get(member.identity_key)
        enriched.append(
            type(member)(
                name=member.name,
                status=member.status,
                join_date=join_member.join_date if join_member else None,
                easy_speak_id=member.easy_speak_id,
            )
        )
    return enriched


def _load_members():
    members = _load_members_from_exports()
    if members:
        return members
    raise ValueError(
        "Keine gültige aktuelle Mitgliederliste in data/raw/Mitglieder gefunden."
    )


def _write_members_csv(members) -> None:
    with open(MEMBERS_CSV_PATH, "w", newline="", encoding="utf-8") as file:
        writer = csv.writer(file)
        writer.writerow(["id", "name", "status", "join_date", "easy_speak_id"])
        for member in members:
            writer.writerow(
                [
                    member.id,
                    member.name,
                    member.status,
                    member.join_date.isoformat() if member.join_date else "",
                    member.easy_speak_id or "",
                ]
            )


def _compare_members(current_members, latest_members):
    current_remaining = list(current_members)
    added: list[str] = []
    status_changes: list[tuple[str, str, str]] = []
    for latest_member in latest_members:
        match = next(
            (
                member
                for member in current_remaining
                if member.id == latest_member.id
                or member.identity_key == latest_member.identity_key
            ),
            None,
        )
        if match is None:
            added.append(latest_member.display_name)
            continue
        current_remaining.remove(match)
        if match.status != latest_member.status:
            status_changes.append(
                (latest_member.display_name, match.status, latest_member.status)
            )

    removed = sorted(member.display_name for member in current_remaining)
    added.sort()
    status_changes.sort()
    return added, removed, status_changes


def sync_members_from_latest_export():
    from src.toastmasters_vpe.identity import consolidate_members
    from src.toastmasters_vpe.parser import parse_members_list

    latest_export = _latest_members_export_path()
    if latest_export is None:
        raise ValueError(
            "Keine gültige aktuelle Mitgliederliste in data/raw/Mitglieder gefunden."
        )

    latest_members, identity_diagnostics = consolidate_members(
        parse_members_list(str(latest_export))
    )
    if not latest_members:
        raise ValueError(f"Keine Mitglieder in {latest_export} gefunden.")

    join_date_export = _latest_join_date_export_path(latest_export)
    if join_date_export is None:
        print(
            "-> Hinweis: Kein passender Anmeldedatum-Export gefunden; "
            "Eintrittsdaten bleiben leer."
        )
    latest_members = _load_members_from_exports()

    current_members = _load_members_from_csv()
    added, removed, status_changes = _compare_members(current_members, latest_members)

    sources = [latest_export.name]
    if join_date_export:
        sources.append(join_date_export.name)
    print(f"-> Prüfe {', '.join(sources)} gegen {MEMBERS_CSV_PATH}")
    print(
        "-> Identitäten: "
        f"{identity_diagnostics.records_processed} Datensätze, "
        f"{identity_diagnostics.unique_identities} eindeutige Mitglieder, "
        f"{identity_diagnostics.duplicate_records_consolidated} Duplikate "
        "zusammengeführt"
    )
    if identity_diagnostics.unresolved_identity_conflicts:
        print(
            "-> Warnung: "
            f"{identity_diagnostics.unresolved_identity_conflicts} "
            "Namenskonflikte mit unterschiedlichen EasySpeak-IDs"
        )

    current_join_dates = {member.name: member.join_date for member in current_members}
    latest_join_dates = {member.name: member.join_date for member in latest_members}
    current_identity_ids = {
        (member.identity_key, member.easy_speak_id) for member in current_members
    }
    latest_identity_ids = {
        (member.identity_key, member.easy_speak_id) for member in latest_members
    }
    if (
        current_members
        and not added
        and not removed
        and not status_changes
        and current_join_dates == latest_join_dates
        and current_identity_ids == latest_identity_ids
        and _members_csv_has_identity_schema()
    ):
        print("-> members.csv ist bereits aktuell")
        return latest_members

    _write_members_csv(latest_members)
    print(
        f"-> {len(latest_members)} Mitglieder in {MEMBERS_CSV_PATH} gespeichert "
        f"(+{len(added)} / -{len(removed)} / ~{len(status_changes)})"
    )
    return latest_members


def _load_data(*, emit_diagnostics: bool = False):
    from src.toastmasters_vpe.models import Meeting, RoleEntry
    from src.toastmasters_vpe.parser import (
        discover_role_history_exports,
        parse_roles,
    )
    from src.toastmasters_vpe.roles import ROLE_MAP
    from src.toastmasters_vpe.stats import build_member_stats

    all_entries: list[RoleEntry] = []
    seen: set[str] = set()

    for file in discover_role_history_exports(RAW_DATA):
        with open(file, "r", encoding="utf-8") as f:
            parsed_rows = parse_roles(f.read(), include_member_ids=True)

        if not parsed_rows:
            continue

        for row in parsed_rows:
            role_key = ROLE_MAP.get(row["Rolle"])
            if role_key is None:
                continue
            entry = RoleEntry(
                date=row["Datum"],
                role=row["Rolle"],
                role_key=role_key,
                member_name=row["Mitglied"],
                easy_speak_id=row.get("MitgliedID"),
            )
            fingerprint = entry.id
            if fingerprint in seen:
                continue
            all_entries.append(entry)
            seen.add(fingerprint)

    meetings: dict[str, Meeting] = {}
    for entry in all_entries:
        if entry.date not in meetings:
            meetings[entry.date] = Meeting(date=entry.date)
        meetings[entry.date].add_role(entry)

    members = _load_members()
    member_ids = {member.id for member in members}
    unassociated = sum(
        1 for entry in all_entries if entry.member_id not in member_ids
    )
    if all_entries and unassociated == len(all_entries):
        print(
            "WARNUNG: Keine der importierten Rollen konnte einem Mitglied "
            "zugeordnet werden. Die Statistiken sind nicht vertrauenswürdig."
        )
    if emit_diagnostics:
        print(
            "-> Rollen ohne zugeordnetes Mitglied: "
            f"{unassociated} von {len(all_entries)}"
        )

    all_member_stats = build_member_stats(members, all_entries)

    return all_entries, meetings, members, all_member_stats


def main():
    print("--- Starte Parser-Prozess (Duplikat-geschützt) ---")
    sync_members_from_latest_export()
    all_entries, meetings, members, all_member_stats = _load_data(
        emit_diagnostics=True
    )

    if all_entries:
        output_path = f"{PROCESSED_DATA}/roles.csv"
        with open(output_path, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["id", "date", "role", "role_key", "member", "easy_speak_id"])
            for entry in all_entries:
                writer.writerow(
                    [
                        entry.id,
                        entry.date,
                        entry.role,
                        entry.role_key,
                        entry.member_name,
                        entry.easy_speak_id or "",
                    ]
                )
        print(f"-> {len(all_entries)} unique role entries saved to {output_path}")
        print(f"-> {len(meetings)} meetings, {len(all_member_stats)} members with stats")
    else:
        print("Keine Rollendaten gefunden.")


def _stats_overview_row(member_stats):
    last_role = member_stats.last_seen()
    days_since = member_stats.days_since_last_role()
    return [
        member_stats.member.name,
        _format_date(member_stats.member.join_date)
        if member_stats.member.join_date
        else "—",
        str(len(member_stats.role_entries)),
        str(member_stats.count("speaker")),
        str(member_stats.count("evaluator")),
        last_role.strftime("%d.%m.%Y") if last_role else "—",
        str(days_since) if days_since is not None else "—",
        str(len(member_stats.upcoming_role_entries)),
    ]


def _print_stats_overview(member_stats_list, *, heading: str) -> None:
    headers = [
        "Name",
        "Entry",
        "Roles",
        "Speeches",
        "Evaluations",
        "Last role",
        "Days since",
        "Upcoming",
    ]
    rows = [_stats_overview_row(member_stats) for member_stats in member_stats_list]
    widths = [
        max(len(header), *(len(row[index]) for row in rows))
        for index, header in enumerate(headers)
    ]

    print(heading)
    print(f"Members included: {len(rows)}")
    print("")
    print("  ".join(header.ljust(widths[index]) for index, header in enumerate(headers)))
    print("  ".join("-" * width for width in widths))
    for row in rows:
        print("  ".join(value.ljust(widths[index]) for index, value in enumerate(row)))


def _milestone_status(member_stats, role_key: str) -> str:
    historical_date = member_stats.first_role_date(role_key)
    if historical_date is not None:
        return _format_date(historical_date)

    planned_date = member_stats.first_upcoming_role_date(role_key)
    if planned_date is not None:
        return f"Planned ({_format_date(planned_date)})"

    return "Not recorded"


def show_stats(name: str | None = None) -> int:
    from src.toastmasters_vpe.identity import normalize_member_name

    _, _, _, all_member_stats = _load_data()

    if name is None:
        active_members = sorted(
            (
                member_stats
                for member_stats in all_member_stats
                if member_stats.member.is_active
            ),
            key=lambda member_stats: member_stats.member.name.casefold(),
        )
        _print_stats_overview(
            active_members,
            heading="=== Member statistics overview ===",
        )
        return 0

    query = normalize_member_name(name).casefold()
    matches = sorted(
        (
            member_stats
            for member_stats in all_member_stats
            if query in member_stats.member.display_name.casefold()
        ),
        key=lambda member_stats: member_stats.member.display_name.casefold(),
    )
    if not matches:
        print(f"No members found matching '{name}'.")
        return 1
    if len(matches) > 1:
        _print_stats_overview(
            matches,
            heading=f"=== Members matching '{name}' ===",
        )
        return 0

    ms = matches[0]
    print(f"Stats for {ms.member.name}")
    print(f"  Speeches:    {ms.count('speaker')}")
    print(f"  Evaluations: {ms.count('evaluator')}")
    print(f"  TT Master:   {ms.count('table_topics_master')}")
    print(f"  Last recorded role: {_format_date(ms.last_seen())}")
    print(f"  Days since:         {ms.days_since_last_role() if ms.last_seen() else '—'}")
    print(f"  Last 90 days: {ms.roles_last_days(90)} roles")
    print(f"  Total roles: {len(ms.role_entries)}")
    print("")
    print("Development:")
    print(f"  Entry date:       {_format_date(ms.member.join_date)}")
    print(f"  First speech:     {_milestone_status(ms, 'speaker')}")
    print(f"  First evaluation: {_milestone_status(ms, 'evaluator')}")
    print(f"  TT Master:        {_milestone_status(ms, 'table_topics_master')}")
    print(f"  Toastmaster:      {_milestone_status(ms, 'toastmaster')}")
    print("")
    print("Upcoming roles:")
    upcoming_roles = sorted(
        ms.upcoming_role_entries,
        key=lambda entry: (date.fromisoformat(entry.date), entry.role.casefold()),
    )
    if not upcoming_roles:
        print("  No upcoming roles recorded.")
    else:
        for entry in upcoming_roles:
            print(
                f"  {date.fromisoformat(entry.date).strftime('%d.%m.%Y')}  "
                f"{entry.role}"
            )
    return 0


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


def _format_date(value):
    return value.strftime("%d.%m.%Y") if value else "offen"


def show_development():
    from src.toastmasters_vpe.development import build_member_development

    _, _, _, all_member_stats = _load_data()
    members = build_member_development(all_member_stats)

    print("=== Entwicklungsübersicht aktiver Mitglieder ===")
    if not members:
        print("")
        print("Keine aktiven Mitglieder gefunden.")
        return

    for member in members:
        speech_status = (
            _format_date(member.first_speech_date)
            if member.first_speech_date
            else f"geplant am {_format_date(member.planned_first_speech_date)}"
            if member.planned_first_speech_date
            else "offen"
        )
        print("")
        print(member.member_name)
        print(f"  Einstieg:          {_format_date(member.join_date)}")
        print(f"  Erste Rede:        {speech_status}")
        print(f"  Erste Evaluation:  {_format_date(member.first_evaluator_date)}")
        print(f"  TT Master:         {_format_date(member.first_tt_master_date)}")
        print(f"  Toastmaster:       {_format_date(member.first_toastmaster_date)}")
        print(
            f"  Letzte Rolle:      {_format_date(member.last_role_date)} "
            f"({member.total_roles} Rollen insgesamt)"
        )


def show_newcomers():
    from src.toastmasters_vpe.newcomers import build_new_member_progress

    _, _, _, all_member_stats = _load_data()
    progress = build_new_member_progress(all_member_stats)

    print("=== Neue Mitglieder: erste Rede ===")
    if not progress:
        print("")
        print("Keine Mitglieder mit Anmeldedatum in den letzten 365 Tagen gefunden.")
        return

    name_width = max(len(member.member_name) for member in progress)
    for member in progress:
        speech_status = (
            f"erste Rede am {member.first_speech_date.strftime('%d.%m.%Y')}"
            if member.has_done_first_speech
            else f"Rede geplant am {member.planned_first_speech_date.strftime('%d.%m.%Y')}"
            if member.planned_first_speech_date
            else "erste Rede noch offen"
        )
        print(
            f"  {member.member_name.ljust(name_width)}  – "
            f"Eintritt {member.join_date.strftime('%d.%m.%Y')}; {speech_status}"
        )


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


def _parse_coverage_args(args: list[str]) -> tuple[date | None, date | None]:
    if len(args) % 2:
        print("Usage: /coverage [--from YYYY-MM-DD] [--to YYYY-MM-DD]")
        raise ValueError

    values: dict[str, date | None] = {"--from": None, "--to": None}
    for index in range(0, len(args), 2):
        option, value = args[index], args[index + 1]
        if option not in values or values[option] is not None:
            print("Usage: /coverage [--from YYYY-MM-DD] [--to YYYY-MM-DD]")
            raise ValueError
        try:
            values[option] = date.fromisoformat(value)
        except ValueError:
            print(f"Invalid date for {option}: {value}")
            raise ValueError

    if values["--from"] and values["--to"] and values["--from"] > values["--to"]:
        print("The --from date must not be after --to.")
        raise ValueError
    return values["--from"], values["--to"]


def show_coverage(args: list[str]) -> int:
    from src.toastmasters_vpe.meeting_coverage import (
        ClubConfigError,
        analyze_coverage,
        limit_to_historical_range,
        load_club_config,
        load_role_history_exports,
        source_coverage_dates,
    )

    try:
        requested_start, requested_end = _parse_coverage_args(args)
        config = load_club_config()
        imported = load_role_history_exports(RAW_DATA)
    except (ClubConfigError, OSError, ValueError):
        return 1

    today = date.today()
    include_today = requested_end is not None and requested_end >= today
    source_range = source_coverage_dates(
        imported.meeting_dates,
        today=today,
        include_today=include_today,
    )

    if requested_start is None:
        if source_range is None:
            print(
                "Could not determine a source coverage range. "
                "Use /coverage --from YYYY-MM-DD --to YYYY-MM-DD."
            )
            return 1
        requested_start = max(source_range[0], config.schedule_start)
    if requested_end is None:
        if source_range is None:
            print(
                "Could not determine a source coverage range. "
                "Use /coverage --from YYYY-MM-DD --to YYYY-MM-DD."
            )
            return 1
        requested_end = source_range[1]

    historical_range = limit_to_historical_range(
        requested_start,
        requested_end,
        today=today,
        include_today=include_today,
    )
    if historical_range is None:
        print("The requested range contains no historical meeting dates.")
        return 1
    start_date, end_date = historical_range
    if (start_date, end_date) != (requested_start, requested_end):
        print(
            f"Note: future dates are excluded from coverage analysis; "
            f"analysing {start_date.isoformat()} through {end_date.isoformat()}."
        )

    report = analyze_coverage(
        start_date,
        end_date,
        config,
        source_meeting_dates=imported.meeting_dates,
        role_entries=imported.role_entries,
    )

    print("MEETING COVERAGE")
    print(
        f"Period: {report.start_date.strftime('%d.%m.%Y')} - "
        f"{report.end_date.strftime('%d.%m.%Y')}"
    )
    print("")
    print(f"Expected regular meetings: {len(report.expected_regular_dates)}")
    print(f"Documented regular meetings: {len(report.documented_regular_dates)}")
    print(f"Missing role data: {len(report.missing_role_data_dates)}")
    print(f"Cancelled meetings: {len(report.cancelled_dates)}")
    print(f"Additional meetings: {len(report.additional_dates)}")
    print(f"Coverage: {report.coverage_percentage:.0f}%")
    print("")
    print("Meeting overview")
    print("-" * 56)
    for meeting in report.meetings:
        print(
            f"{meeting.meeting_date.strftime('%d.%m.%Y')}  "
            f"{meeting.status:<24} {meeting.role_count} roles"
        )

    print("")
    print("Dates requiring investigation:")
    if report.missing_role_data_dates:
        for meeting_date in report.missing_role_data_dates:
            if meeting_date in report.source_without_roles_dates:
                detail = "source date present, no roles"
            else:
                detail = "no source date"
            print(f"- {meeting_date.strftime('%d.%m.%Y')} ({detail})")
    else:
        print("- None")
    print("")
    print(
        "Note: Missing role data does not necessarily mean that the meeting "
        "did not take place."
    )
    return 0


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
        return show_stats(" ".join(argv[1:]) if len(argv) > 1 else None)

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

    if command in {"newcomers", "newcomer", "neue-mitglieder"}:
        show_newcomers()
        return 0

    if command in {"development", "entwicklung"}:
        show_development()
        return 0

    if command in {"recommendations", "recommend", "recs"}:
        show_recommendations()
        return 0

    if command == "coverage":
        return show_coverage(argv[1:])

    print(f"Unknown command: {argv[0]}")
    print("")
    print_help()
    return 1


if __name__ == "__main__":
    raise SystemExit(dispatch(sys.argv[1:]))
