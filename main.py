import csv
import glob
import os
import sys

import pandas as pd

from src.toastmasters_vpe.models import Meeting, RoleEntry
from src.toastmasters_vpe.parser import parse_members_list, parse_roles
from src.toastmasters_vpe.roles import ROLE_MAP
from src.toastmasters_vpe.stats import build_member_stats, inactivity_score

RAW_DATA = "data/raw"
PROCESSED_DATA = "data/processed"

os.makedirs(PROCESSED_DATA, exist_ok=True)


def _load_data():
    all_entries: list[RoleEntry] = []
    seen: set[str] = set()

    for file in glob.glob(f"{RAW_DATA}/*Rollen nach Treffen*.html"):
        with open(file, "r", encoding="utf-8") as f:
            df = parse_roles(f.read())

        if not isinstance(df, pd.DataFrame) or df.empty:
            continue

        for _, row in df.iterrows():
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

    member_file = f"{RAW_DATA}/Toastmasters - easySPEAK Europe - Berliner Redekünstler __ Mitgliederliste.html"
    members = parse_members_list(member_file) if os.path.exists(member_file) else []

    all_member_stats = build_member_stats(members, all_entries)

    return all_entries, meetings, members, all_member_stats


def main():
    print("--- Starte Parser-Prozess (Duplikat-geschützt) ---")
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

    if members:
        output_members = f"{PROCESSED_DATA}/members.csv"
        with open(output_members, "w", newline="", encoding="utf-8") as f:
            writer = csv.writer(f)
            writer.writerow(["id", "name", "status"])
            for m in members:
                writer.writerow([m.id, m.name, m.status])
        print(f"-> {len(members)} members saved to {output_members}")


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
    _, _, _, all_member_stats = _load_data()

    ranked = sorted(all_member_stats, key=inactivity_score, reverse=True)

    print("Most inactive members:")
    for i, ms in enumerate(ranked, 1):
        days = ms.days_since_last_role()
        label = f"{days} days" if days is not None else "never seen"
        print(f"  {i}. {ms.member.name} – {label}")


if __name__ == "__main__":
    if len(sys.argv) >= 3 and sys.argv[1] == "stats":
        show_stats(sys.argv[2])
    elif len(sys.argv) >= 2 and sys.argv[1] == "inactivity":
        show_inactivity()
    else:
        main()
