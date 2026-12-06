import csv
import re
from dataclasses import asdict, is_dataclass
from datetime import date, datetime
from html import unescape
from pathlib import Path
from typing import Any, List

from .identity import extract_easy_speak_id, normalize_member_name
from .models import Member


_TAG_RE = re.compile(r"<[^>]+>")
_TABLE_RE = re.compile(
    r'<table[^>]*class="forumline"[^>]*>(?P<body>.*?)</table>',
    re.IGNORECASE | re.DOTALL,
)
_ROW_RE = re.compile(r"<tr[^>]*>(?P<body>.*?)</tr>", re.IGNORECASE | re.DOTALL)
_CELL_RE = re.compile(r"<t[dh][^>]*>(?P<body>.*?)</t[dh]>", re.IGNORECASE | re.DOTALL)
_PROFILE_LINK_RE = re.compile(
    r'<a[^>]*href="(?P<href>[^"]*mode=viewprofile[^"]*)"[^>]*>(?P<name>.*?)</a>',
    re.IGNORECASE | re.DOTALL,
)
_STATUS_RE = re.compile(
    r'<span[^>]*id="email_status_[^"]*"[^>]*>(?P<status>.*?)</span>',
    re.IGNORECASE | re.DOTALL,
)
_JOIN_DATE_RE = re.compile(
    r'<td[^>]*\bid="column_s_[^"]*"[^>]*>(?P<date>.*?)</td>',
    re.IGNORECASE | re.DOTALL,
)
_JOIN_DATE_LABEL_RE = re.compile(
    r'<div[^>]*\bid="(?:email|phone)_l_column_s"[^>]*>(?P<label>.*?)</div>',
    re.IGNORECASE | re.DOTALL,
)
ROLE_EXPORT_GLOB = "*Rollen nach Treffen*.html"


def discover_role_history_exports(raw_data: str | Path = "data/raw") -> list[Path]:
    """Find all role-history exports below the raw-data directory."""
    root = Path(raw_data)
    paths = {
        path.resolve()
        for path in root.rglob(ROLE_EXPORT_GLOB)
        if path.is_file()
    }
    return sorted(paths, key=lambda path: str(path))


def _strip_html(value: str) -> str:
    text = _TAG_RE.sub(" ", value)
    text = unescape(text)
    text = text.replace("\xa0", " ")
    return " ".join(text.split())


def parse_meeting_dates(html_content: str) -> list[date]:
    """Return all meeting dates represented by role-table columns."""
    meeting_dates: set[date] = set()

    for table_match in _TABLE_RE.finditer(html_content):
        rows = list(_ROW_RE.finditer(table_match.group("body")))
        if not rows:
            continue

        header_cells = [
            _strip_html(cell.group("body"))
            for cell in _CELL_RE.finditer(rows[0].group("body"))
        ]
        if not header_cells or header_cells[0] != "Name":
            continue

        for value in header_cells[1:]:
            parsed_date = parse_date(value)
            if parsed_date is not None:
                meeting_dates.add(parsed_date)

    return sorted(meeting_dates)


def parse_roles(
    html_content: str,
    *,
    include_member_ids: bool = False,
) -> list[dict[str, str]]:
    title_match = re.search(
        r'<span class="smalltitle">\[(?P<title>.*?)\]</span>',
        html_content,
        re.IGNORECASE | re.DOTALL,
    )
    meeting_date = "Unbekannt"
    if title_match:
        match = re.search(r"(\d{2}\s\w{3}\.\s\d{2})", _strip_html(title_match.group("title")))
        if match:
            meeting_date = match.group(1)

    all_data: list[dict[str, str]] = []

    for table_match in _TABLE_RE.finditer(html_content):
        rows = list(_ROW_RE.finditer(table_match.group("body")))
        if not rows:
            continue

        header_cells = [
            _strip_html(cell.group("body"))
            for cell in _CELL_RE.finditer(rows[0].group("body"))
        ]
        if not header_cells or header_cells[0] != "Name":
            continue

        column_dates = header_cells[1:]

        for row_match in rows[1:]:
            cols = [cell.group("body") for cell in _CELL_RE.finditer(row_match.group("body"))]
            if len(cols) <= 1:
                continue

            role = _strip_html(cols[0])
            for index, col in enumerate(cols[1:]):
                date_for_col = column_dates[index] if index < len(column_dates) else meeting_date
                parsed_date = parse_date(date_for_col)
                iso_date = parsed_date.isoformat() if parsed_date else date_for_col

                for link in _PROFILE_LINK_RE.finditer(col):
                    raw_name = _strip_html(link.group("name"))
                    clean_name = normalize_member_name(raw_name)
                    if clean_name:
                        row = {
                            "Datum": iso_date,
                            "Rolle": role,
                            "Mitglied": clean_name,
                        }
                        if include_member_ids:
                            easy_speak_id = extract_easy_speak_id(link.group("href"))
                            if easy_speak_id:
                                row["MitgliedID"] = easy_speak_id
                        all_data.append(row)

    return all_data


_DE_MONTHS = {
    "Jan.": "Jan",
    "Feb.": "Feb",
    "Mär.": "Mar",
    "Apr.": "Apr",
    "Mai": "May",
    "Jun.": "Jun",
    "Jul.": "Jul",
    "Aug.": "Aug",
    "Sep.": "Sep",
    "Okt.": "Oct",
    "Nov.": "Nov",
    "Dez.": "Dec",
}


def parse_date(date_str: str) -> date | None:
    normalized = date_str
    for de, en in _DE_MONTHS.items():
        normalized = normalized.replace(de, en)
    for fmt in ("%d %b %y", "%d %b. %y"):
        try:
            return datetime.strptime(normalized, fmt).date()
        except ValueError:
            continue
    return None


def export_to_csv(data: list[Any], output_path: str) -> None:
    if not data:
        return

    first_item = data[0]
    if isinstance(first_item, dict):
        fieldnames = list(first_item.keys())
        rows = data
    else:
        rows = []
        for item in data:
            if hasattr(item, "model_dump"):
                rows.append(item.model_dump())
            elif is_dataclass(item):
                rows.append(asdict(item))
            else:
                rows.append(vars(item))
        fieldnames = list(rows[0].keys())

    with open(output_path, "w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
        writer.writeheader()
        writer.writerows(rows)


def clean_member_name(name: str) -> str:
    return normalize_member_name(name)


def is_join_date_export(file_path: str) -> bool:
    with open(file_path, "r", encoding="utf-8") as file:
        html_content = file.read()

    labels = [
        _strip_html(match.group("label")).casefold()
        for match in _JOIN_DATE_LABEL_RE.finditer(html_content)
    ]
    return "anmeldedatum" in labels


def is_membership_export(file_path: str) -> bool:
    """Return whether an HTML file has the expected member-list structure."""
    path = Path(file_path)
    if "rollen nach treffen" in path.name.casefold():
        return False

    html_content = path.read_text(encoding="utf-8")
    return bool(
        _PROFILE_LINK_RE.search(html_content)
        and _STATUS_RE.search(html_content)
    )


def parse_members_list(file_path: str) -> List[Member]:
    with open(file_path, "r", encoding="utf-8") as file:
        html_content = file.read()

    matches = list(_PROFILE_LINK_RE.finditer(html_content))
    has_join_date_column = any(
        _strip_html(match.group("label")).casefold() == "anmeldedatum"
        for match in _JOIN_DATE_LABEL_RE.finditer(html_content)
    )
    members: list[Member] = []

    for index, match in enumerate(matches):
        raw_name = _strip_html(match.group("name"))
        clean_name = clean_member_name(raw_name)
        if not clean_name:
            continue

        next_start = matches[index + 1].start() if index + 1 < len(matches) else len(html_content)
        section = html_content[match.end():next_start]
        status_match = _STATUS_RE.search(section)
        status_text = _strip_html(status_match.group("status")) if status_match else "Member"
        status = "Inactive Member" if "Inactive" in status_text else "Active Member"
        join_date_match = _JOIN_DATE_RE.search(section)
        join_date = (
            parse_date(_strip_html(join_date_match.group("date")))
            if has_join_date_column and join_date_match
            else None
        )
        members.append(
            Member(
                name=clean_name,
                status=status,
                join_date=join_date,
                easy_speak_id=extract_easy_speak_id(match.group("href")),
            )
        )

    return members
