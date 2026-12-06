from __future__ import annotations

import calendar
from dataclasses import dataclass
from datetime import date, timedelta
from pathlib import Path
from typing import Iterable

import yaml

from .models import RoleEntry
from .parser import parse_date, parse_meeting_dates, parse_roles
from .roles import ROLE_MAP


ROLE_EXPORT_GLOB = "*Rollen nach Treffen*.html"
WEEKDAY_NAMES = {
    "monday": 0,
    "tuesday": 1,
    "wednesday": 2,
    "thursday": 3,
    "friday": 4,
    "saturday": 5,
    "sunday": 6,
}


class ClubConfigError(ValueError):
    """Raised when the club configuration is missing or invalid."""


@dataclass(frozen=True)
class SchedulePeriod:
    valid_from: date
    valid_until: date | None
    weekday: int
    occurrences: tuple[int, ...]
    optional_occurrences: tuple[int, ...]


@dataclass(frozen=True)
class ClubConfig:
    schedule_start: date
    schedule_periods: tuple[SchedulePeriod, ...]
    cancelled_dates: frozenset[date]
    additional_dates: frozenset[date]


@dataclass(frozen=True)
class RoleHistoryImport:
    meeting_dates: frozenset[date]
    role_entries: tuple[RoleEntry, ...]


@dataclass(frozen=True)
class MeetingCoverage:
    meeting_date: date
    status: str
    role_count: int


@dataclass(frozen=True)
class CoverageReport:
    start_date: date
    end_date: date
    expected_regular_dates: tuple[date, ...]
    documented_regular_dates: tuple[date, ...]
    missing_role_data_dates: tuple[date, ...]
    source_without_roles_dates: tuple[date, ...]
    absent_from_source_dates: tuple[date, ...]
    cancelled_dates: tuple[date, ...]
    optional_dates: tuple[date, ...]
    additional_dates: tuple[date, ...]
    meetings: tuple[MeetingCoverage, ...]

    @property
    def coverage_percentage(self) -> float:
        denominator = len(self.expected_regular_dates) - len(self.cancelled_dates)
        if denominator <= 0:
            return 100.0
        return len(self.documented_regular_dates) / denominator * 100


def _parse_config_date(value: object, field_name: str, *, allow_none: bool) -> date | None:
    if value is None and allow_none:
        return None
    if not isinstance(value, str):
        raise ClubConfigError(f"{field_name} must be an ISO date (YYYY-MM-DD).")
    try:
        return date.fromisoformat(value)
    except ValueError as exc:
        raise ClubConfigError(
            f"{field_name} must be an ISO date (YYYY-MM-DD), got {value!r}."
        ) from exc


def _parse_occurrences(value: object, field_name: str) -> tuple[int, ...]:
    if not isinstance(value, list) or not value:
        raise ClubConfigError(f"{field_name} must be a non-empty list of 1-5.")
    if any(not isinstance(item, int) or not 1 <= item <= 5 for item in value):
        raise ClubConfigError(f"{field_name} must contain only integers from 1 to 5.")
    result = tuple(sorted(set(value)))
    if len(result) != len(value):
        raise ClubConfigError(f"{field_name} must not contain duplicates.")
    return result


def load_club_config(path: str | Path = "config/club.yaml") -> ClubConfig:
    config_path = Path(path)
    if not config_path.exists():
        raise ClubConfigError(
            f"Club configuration not found at {config_path}. "
            "Create config/club.yaml or pass a valid configuration path."
        )

    try:
        raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    except yaml.YAMLError as exc:
        raise ClubConfigError(f"Could not parse {config_path}: {exc}") from exc
    except OSError as exc:
        raise ClubConfigError(f"Could not read {config_path}: {exc}") from exc

    if not isinstance(raw, dict):
        raise ClubConfigError("The club configuration must contain a YAML mapping.")

    schedule_start = _parse_config_date(
        raw.get("schedule_start"),
        "schedule_start",
        allow_none=False,
    )
    schedule_data = raw.get("meeting_schedule")
    if not isinstance(schedule_data, list) or not schedule_data:
        raise ClubConfigError("meeting_schedule must be a non-empty list.")

    periods: list[SchedulePeriod] = []
    for index, item in enumerate(schedule_data, 1):
        field_prefix = f"meeting_schedule[{index}]"
        if not isinstance(item, dict):
            raise ClubConfigError(f"{field_prefix} must be a mapping.")

        valid_from = _parse_config_date(
            item.get("valid_from"),
            f"{field_prefix}.valid_from",
            allow_none=True,
        ) or schedule_start
        valid_until = _parse_config_date(
            item.get("valid_until"),
            f"{field_prefix}.valid_until",
            allow_none=True,
        )
        if valid_until is not None and valid_until < valid_from:
            raise ClubConfigError(
                f"{field_prefix}.valid_until must not be before valid_from."
            )

        weekday_name = item.get("weekday")
        if not isinstance(weekday_name, str) or weekday_name.casefold() not in WEEKDAY_NAMES:
            valid_names = ", ".join(WEEKDAY_NAMES)
            raise ClubConfigError(
                f"{field_prefix}.weekday must be one of: {valid_names}."
            )

        occurrences = _parse_occurrences(
            item.get("occurrences"),
            f"{field_prefix}.occurrences",
        )
        optional_occurrences = item.get("optional_occurrences", [])
        if not isinstance(optional_occurrences, list):
            raise ClubConfigError(
                f"{field_prefix}.optional_occurrences must be a list when provided."
            )
        if any(
            not isinstance(value, int) or not 1 <= value <= 5
            for value in optional_occurrences
        ):
            raise ClubConfigError(
                f"{field_prefix}.optional_occurrences must contain only integers from 1 to 5."
            )
        if set(occurrences) & set(optional_occurrences):
            raise ClubConfigError(
                f"{field_prefix} cannot mark the same occurrence as regular and optional."
            )

        periods.append(
            SchedulePeriod(
                valid_from=valid_from,
                valid_until=valid_until,
                weekday=WEEKDAY_NAMES[weekday_name.casefold()],
                occurrences=occurrences,
                optional_occurrences=tuple(sorted(set(optional_occurrences))),
            )
        )

    periods.sort(key=lambda period: period.valid_from)
    for previous, current in zip(periods, periods[1:]):
        if previous.valid_until is None or current.valid_from <= previous.valid_until:
            raise ClubConfigError(
                "meeting_schedule periods overlap; set non-overlapping valid_from "
                "and valid_until dates."
            )

    exceptions = raw.get("meeting_exceptions", {})
    if not isinstance(exceptions, dict):
        raise ClubConfigError("meeting_exceptions must be a mapping.")

    def parse_exception_dates(field_name: str) -> frozenset[date]:
        values = exceptions.get(field_name, [])
        if not isinstance(values, list):
            raise ClubConfigError(f"meeting_exceptions.{field_name} must be a list.")
        return frozenset(
            _parse_config_date(
                value,
                f"meeting_exceptions.{field_name}",
                allow_none=False,
            )
            for value in values
        )

    cancelled_dates = parse_exception_dates("cancelled")
    additional_dates = parse_exception_dates("additional")
    if cancelled_dates & additional_dates:
        raise ClubConfigError(
            "A meeting date cannot be both cancelled and additional."
        )

    return ClubConfig(
        schedule_start=schedule_start,
        schedule_periods=tuple(periods),
        cancelled_dates=cancelled_dates,
        additional_dates=additional_dates,
    )


def _occurrence_date(year: int, month: int, weekday: int, occurrence: int) -> date | None:
    month_days = calendar.monthcalendar(year, month)
    matching_days = [week[weekday] for week in month_days if week[weekday]]
    if occurrence > len(matching_days):
        return None
    return date(year, month, matching_days[occurrence - 1])


def _months_between(start_date: date, end_date: date) -> Iterable[tuple[int, int]]:
    current = date(start_date.year, start_date.month, 1)
    last = date(end_date.year, end_date.month, 1)
    while current <= last:
        yield current.year, current.month
        if current.month == 12:
            current = date(current.year + 1, 1, 1)
        else:
            current = date(current.year, current.month + 1, 1)


def calculate_expected_meetings(
    start_date: date,
    end_date: date,
    config: ClubConfig,
) -> tuple[set[date], set[date]]:
    if start_date > end_date:
        raise ValueError("start_date must not be after end_date.")

    regular_dates: set[date] = set()
    optional_dates: set[date] = set()
    for year, month in _months_between(start_date, end_date):
        for period in config.schedule_periods:
            month_start = date(year, month, 1)
            month_end = date(year, month, calendar.monthrange(year, month)[1])
            if period.valid_until is not None and period.valid_until < month_start:
                continue
            if period.valid_from > month_end:
                continue

            for occurrence in period.occurrences:
                meeting_date = _occurrence_date(year, month, period.weekday, occurrence)
                if (
                    meeting_date is not None
                    and start_date <= meeting_date <= end_date
                    and period.valid_from <= meeting_date
                    and (period.valid_until is None or meeting_date <= period.valid_until)
                ):
                    regular_dates.add(meeting_date)
            for occurrence in period.optional_occurrences:
                meeting_date = _occurrence_date(year, month, period.weekday, occurrence)
                if (
                    meeting_date is not None
                    and start_date <= meeting_date <= end_date
                    and period.valid_from <= meeting_date
                    and (period.valid_until is None or meeting_date <= period.valid_until)
                ):
                    optional_dates.add(meeting_date)

    return regular_dates, optional_dates


def load_role_history_exports(raw_data: str | Path = "data/raw") -> RoleHistoryImport:
    raw_path = Path(raw_data)
    meeting_dates: set[date] = set()
    role_entries: list[RoleEntry] = []
    seen: set[tuple[str, str, str]] = set()

    for path in sorted(raw_path.glob(ROLE_EXPORT_GLOB)):
        html_content = path.read_text(encoding="utf-8")
        meeting_dates.update(parse_meeting_dates(html_content))
        for row in parse_roles(html_content):
            role_key = ROLE_MAP.get(row["Rolle"])
            if role_key is None:
                continue
            fingerprint = (row["Datum"], row["Rolle"], row["Mitglied"])
            if fingerprint in seen:
                continue
            role_entries.append(
                RoleEntry(
                    date=row["Datum"],
                    role=row["Rolle"],
                    role_key=role_key,
                    member_name=row["Mitglied"],
                )
            )
            seen.add(fingerprint)

    return RoleHistoryImport(
        meeting_dates=frozenset(meeting_dates),
        role_entries=tuple(role_entries),
    )


def _role_counts(role_entries: Iterable[RoleEntry]) -> dict[date, int]:
    counts: dict[date, int] = {}
    seen: set[tuple[str, str, str]] = set()
    for entry in role_entries:
        fingerprint = (entry.date, entry.role, entry.member_name)
        if fingerprint in seen:
            continue
        seen.add(fingerprint)
        try:
            parsed_date = date.fromisoformat(entry.date)
        except ValueError:
            parsed_date = parse_date(entry.date)
        if parsed_date is not None:
            counts[parsed_date] = counts.get(parsed_date, 0) + 1
    return counts


def analyze_coverage(
    start_date: date,
    end_date: date,
    config: ClubConfig,
    *,
    source_meeting_dates: Iterable[date] = (),
    role_entries: Iterable[RoleEntry] = (),
) -> CoverageReport:
    regular_dates, optional_dates = calculate_expected_meetings(
        start_date,
        end_date,
        config,
    )
    source_dates = {
        meeting_date
        for meeting_date in source_meeting_dates
        if start_date <= meeting_date <= end_date
    }
    counts = _role_counts(role_entries)

    cancelled_dates = sorted(
        meeting_date
        for meeting_date in (
            (regular_dates | optional_dates | config.additional_dates)
            & config.cancelled_dates
        )
        if start_date <= meeting_date <= end_date
    )
    cancelled_set = set(cancelled_dates)
    active_regular_dates = regular_dates - cancelled_set
    documented_regular_dates = sorted(
        meeting_date
        for meeting_date in active_regular_dates
        if counts.get(meeting_date, 0) > 0
    )
    source_without_roles_dates = sorted(
        meeting_date
        for meeting_date in active_regular_dates
        if meeting_date in source_dates and counts.get(meeting_date, 0) == 0
    )
    absent_from_source_dates = sorted(
        meeting_date
        for meeting_date in active_regular_dates
        if meeting_date not in source_dates
    )
    additional_dates = sorted(
        ((source_dates & config.additional_dates) - cancelled_set)
        | (
            source_dates
            - regular_dates
            - optional_dates
            - cancelled_set
            - config.additional_dates
        )
    )
    optional_report_dates = sorted(optional_dates - regular_dates - cancelled_set)
    missing_role_data_dates = sorted(
        set(source_without_roles_dates) | set(absent_from_source_dates)
    )

    overview_dates = (
        set(regular_dates)
        | set(optional_report_dates)
        | set(additional_dates)
        | set(cancelled_dates)
    )
    meetings = []
    for meeting_date in sorted(overview_dates):
        if meeting_date in cancelled_dates:
            status = "Cancelled"
        elif meeting_date in regular_dates:
            if meeting_date in documented_regular_dates:
                status = "Documented"
            elif meeting_date in source_without_roles_dates:
                status = "Source present, no roles"
            else:
                status = "Missing role data"
        elif meeting_date in optional_report_dates:
            status = "Optional"
        else:
            status = "Additional"
        meetings.append(
            MeetingCoverage(
                meeting_date=meeting_date,
                status=status,
                role_count=counts.get(meeting_date, 0),
            )
        )

    return CoverageReport(
        start_date=start_date,
        end_date=end_date,
        expected_regular_dates=tuple(sorted(regular_dates)),
        documented_regular_dates=tuple(documented_regular_dates),
        missing_role_data_dates=tuple(missing_role_data_dates),
        source_without_roles_dates=tuple(source_without_roles_dates),
        absent_from_source_dates=tuple(absent_from_source_dates),
        cancelled_dates=tuple(cancelled_dates),
        optional_dates=tuple(optional_report_dates),
        additional_dates=tuple(additional_dates),
        meetings=tuple(meetings),
    )


def source_coverage_dates(
    source_meeting_dates: Iterable[date],
    *,
    today: date,
    include_today: bool = False,
) -> tuple[date, date] | None:
    historical_dates = [
        meeting_date
        for meeting_date in source_meeting_dates
        if meeting_date < today or (include_today and meeting_date == today)
    ]
    if not historical_dates:
        return None
    return min(historical_dates), max(historical_dates)


def limit_to_historical_range(
    start_date: date,
    end_date: date,
    *,
    today: date,
    include_today: bool = False,
) -> tuple[date, date] | None:
    historical_end = today if include_today else today - timedelta(days=1)
    end_date = min(end_date, historical_end)
    if start_date > end_date:
        return None
    return start_date, end_date
