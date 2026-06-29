import os
import re
from datetime import datetime
from typing import List

import pandas as pd
from bs4 import BeautifulSoup

from .models import Member


def parse_roles(html_content):
    soup = BeautifulSoup(html_content, "html.parser")

    # 1. Datum aus dem Kopfbereich ziehen (als Fallback, falls Spalten-Datums fehlen)
    # Sucht nach [Name - DD MMM. YY] im Titel
    title_span = soup.find("span", class_="smalltitle")
    meeting_date = "Unbekannt"
    if title_span:
        match = re.search(r"(\d{2}\s\w{3}\.\s\d{2})", title_span.text)
        if match:
            meeting_date = match.group(1)

    tables = soup.find_all("table", {"class": "forumline"})
    if not tables:
        return pd.DataFrame()

    all_data = []

    for table in tables:
        rows = table.find_all("tr")
        if not rows:
            continue

        # 2. Datum aus den Tabellen-Headern (<th>) extrahieren
        # Dies ist der entscheidende Teil für dein HTML
        header_row = rows[0]
        headers = header_row.find_all("th")
        # Wir erstellen eine Liste der Daten pro Spalte, beginnend ab Spalte 1
        column_dates = [h.get_text(strip=True) for h in headers[1:]]

        # 3. Zeilen durchlaufen
        for row in rows[1:]:
            cols = row.find_all("td")
            if len(cols) > 1:
                rolle = cols[0].get_text(strip=True)

                # Wir gehen durch die Zellen mit den Mitgliedern (ab Spalte 1)
                for i, col in enumerate(cols[1:]):
                    # Wenn die Spalte ein Datum hat, nutzen wir es, sonst den Fallback
                    date_for_col = (
                        column_dates[i] if i < len(column_dates) else meeting_date
                    )

                    parsed_date = parse_date(date_for_col)
                    iso_date = parsed_date.isoformat() if parsed_date else date_for_col
                    links = col.find_all("a", class_="genmed")
                    for link in links:
                        raw_name = link.get_text(strip=True)
                        clean_name = re.sub(r"^\d+\s*", "", raw_name).rstrip("√").strip()
                        all_data.append(
                            {
                                "Datum": iso_date,
                                "Rolle": rolle,
                                "Mitglied": clean_name,
                            }
                        )

    return pd.DataFrame(all_data)


_DE_MONTHS = {
    "Jan.": "Jan", "Feb.": "Feb", "Mär.": "Mar", "Apr.": "Apr",
    "Mai":  "May", "Jun.": "Jun", "Jul.": "Jul", "Aug.": "Aug",
    "Sep.": "Sep", "Okt.": "Oct", "Nov.": "Nov", "Dez.": "Dec",
}


def parse_date(date_str: str) -> datetime.date:
    normalized = date_str
    for de, en in _DE_MONTHS.items():
        normalized = normalized.replace(de, en)
    for fmt in ("%d %b %y", "%d %b. %y"):
        try:
            return datetime.strptime(normalized, fmt).date()
        except ValueError:
            continue
    return None


def export_to_csv(data, output_path):
    # Wenn data bereits ein DataFrame ist (von parse_roles), direkt speichern
    if isinstance(data, pd.DataFrame):
        data.to_csv(output_path, index=False)
    else:
        # Wenn es eine Liste von Pydantic-Modellen ist (wie vermutlich bei Mitgliedern)
        df = pd.DataFrame([item.model_dump() for item in data])
        df.to_csv(output_path, index=False)


def clean_member_name(name: str) -> str:
    # 1. Anführungszeichen entfernen
    name = name.replace('"', "").strip()
    # 2. Alles ab dem ersten Komma entfernen (Titel wie ACG, ALB etc.)
    name = re.split(r",", name)[0]
    return name.strip()


def parse_members_list(file_path: str) -> List[Member]:
    with open(file_path, "r", encoding="utf-8") as f:
        soup = BeautifulSoup(f, "html.parser")

    members = []

    # Suche alle Elemente, die den Namen enthalten.
    # In easySpeak sind Namen oft in einem span mit der Klasse 'gen'
    # innerhalb eines Links, der zum Profil führt.
    for name_element in soup.find_all(
        "a", href=lambda x: x and "mode=viewprofile" in x
    ):
        raw_name = name_element.get_text(strip=True)
        clean_name = clean_member_name(raw_name)

        # Status-Logik:
        # Da wir die Mitgliederliste parsen, sind das per Definition aktive Mitglieder
        parent_row = name_element.find_parent("tr")
        status = "Active"

        if parent_row:
            # Beispiel: EasySpeak hat oft eine CSS-Klasse wie 'gensmall' für Status-Infos
            # Hier müsstest du ggf. kurz schauen, wie dein HTML genau aussieht
            status_element = parent_row.find("span", class_="gensmall")
            if status_element and "Inactive" in status_element.get_text():
                status = "Inactive"

        if clean_name:
            members.append(Member(name=clean_name, status=status))

    return members
