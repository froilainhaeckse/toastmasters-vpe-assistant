import glob
import os
import uuid
from dataclasses import asdict

import pandas as pd

from src.toastmasters_vpe.parser import (
    export_to_csv,
    parse_members_list,
    parse_roles,
)
from src.toastmasters_vpe.roles import ROLE_MAP

# Verzeichnisse definieren
RAW_DATA = "data/raw"
PROCESSED_DATA = "data/processed"

os.makedirs(PROCESSED_DATA, exist_ok=True)

_NS = uuid.UUID("a1b2c3d4-e5f6-7890-abcd-ef1234567890")


def stable_id(*parts: str) -> str:
    return str(uuid.uuid5(_NS, "|".join(parts)))


def main():
    print("--- Starte Parser-Prozess (Duplikat-geschützt) ---")
    all_data = []
    seen_entries = set()

    role_files = glob.glob(f"{RAW_DATA}/*Rollen nach Treffen*.html")

    for file in role_files:
        print(f"Verarbeite: {os.path.basename(file)}")
        with open(file, "r", encoding="utf-8") as f:
            html_content = f.read()
            df = parse_roles(html_content)

            if isinstance(df, pd.DataFrame) and not df.empty:
                for _, row in df.iterrows():
                    fingerprint = f"{row['Datum']}|{row['Rolle']}|{row['Mitglied']}"

                    if fingerprint not in seen_entries:
                        entry = {"id": stable_id(row['Datum'], row['Rolle'], row['Mitglied'])}
                        entry.update(row.to_dict())
                        all_data.append(entry)
                        seen_entries.add(fingerprint)

    if all_data:
        output_path = f"{PROCESSED_DATA}/roles.csv"
        export_to_csv(pd.DataFrame(all_data), output_path)
        print(
            f"-> {len(all_data)} einzigartige Rolleneinträge in {output_path} gespeichert."
        )
    else:
        print("Keine Rollendaten gefunden.")

    # 2. Mitglieder verarbeiten (bleibt wie es war)
    member_file = f"{RAW_DATA}/Toastmasters - easySPEAK Europe - Berliner Redekünstler __ Mitgliederliste.html"
    if os.path.exists(member_file):
        print(f"Verarbeite Mitgliederliste...")
        members = parse_members_list(member_file)

        members_data = [
            {"id": stable_id(m.name), **asdict(m)}
            for m in members
        ]
        output_members = f"{PROCESSED_DATA}/members.csv"
        export_to_csv(pd.DataFrame(members_data), output_members)
        print(f"-> {len(members)} Mitglieder in {output_members} gespeichert.")


if __name__ == "__main__":
    main()
