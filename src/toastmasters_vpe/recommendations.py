from __future__ import annotations

from dataclasses import dataclass
from datetime import date
from pathlib import Path
import re

import yaml

from .roles import ROLE_MAP


@dataclass(frozen=True)
class RoleProfile:
    role_key: str
    label: str
    slots_per_meeting: int = 1


@dataclass(frozen=True)
class DevelopmentGuideline:
    basic: dict[str, object]
    preferred: dict[str, object]


@dataclass(frozen=True)
class RecommendationSettings:
    default_role_keys: tuple[str, ...]
    supporting_role_keys: tuple[str, ...]
    excluded_role_keys: tuple[str, ...]
    excluded_member_name_patterns: tuple[str, ...]
    display_limit: int
    recent_activity_days: int


@dataclass(frozen=True)
class RoleRecommendation:
    member_name: str
    role_key: str
    role_label: str
    category: str
    guideline_level: str | None
    prior_role_count: int
    days_since_any_role: int | None
    days_since_same_role: int | None
    days_since_relevant_role: int | None
    relevant_role_counts: tuple[tuple[str, int], ...]
    upcoming_assignments: tuple[str, ...]
    nearby_assignments: tuple[str, ...]
    upcoming_same_role: bool
    activity_category: str


@dataclass(frozen=True)
class MeetingRecommendations:
    meeting_date: date
    role_recommendations: dict[str, list[RoleRecommendation]]
    assigned_members: dict[str, tuple[str, ...]]
    open_slots: dict[str, int]


ROLE_PROFILES: tuple[RoleProfile, ...] = tuple(
    RoleProfile(
        role_key=role_key,
        label=label,
        slots_per_meeting=3 if role_key in {"speaker", "evaluator"} else 1,
    )
    for label, role_key in ROLE_MAP.items()
)
ROLE_PROFILE_MAP = {profile.role_key: profile for profile in ROLE_PROFILES}
DEFAULT_ROLE_KEYS = (
    "speaker",
    "evaluator",
    "table_topics_master",
    "toastmaster",
    "general_evaluator",
)
DEFAULT_SUPPORTING_ROLE_KEYS = tuple(
    profile.role_key
    for profile in ROLE_PROFILES
    if profile.role_key not in DEFAULT_ROLE_KEYS
    and profile.role_key != "president"
)


def _load_club_config(path: str | Path = "config/club.yaml") -> dict:
    config_path = Path(path)
    try:
        raw = yaml.safe_load(config_path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise ValueError(f"Could not read development configuration: {exc}") from exc
    except yaml.YAMLError as exc:
        raise ValueError(f"Could not parse development configuration: {exc}") from exc

    if not isinstance(raw, dict):
        raise ValueError("Club configuration must contain a YAML mapping.")
    return raw


def load_development_guidelines(
    path: str | Path = "config/club.yaml",
) -> dict[str, DevelopmentGuideline]:
    raw = _load_club_config(path)
    raw_guidelines = raw.get("development_guidelines", {})
    if not isinstance(raw_guidelines, dict):
        raise ValueError("development_guidelines must be a YAML mapping.")

    guidelines: dict[str, DevelopmentGuideline] = {}
    for role_key, value in raw_guidelines.items():
        if role_key not in ROLE_PROFILE_MAP:
            raise ValueError(
                f"development_guidelines contains unknown role key {role_key!r}."
            )
        if not isinstance(value, dict):
            raise ValueError(f"Guideline for {role_key} must be a YAML mapping.")
        basic = value.get("basic", {})
        preferred = value.get("preferred", {})
        for level, criteria in (("basic", basic), ("preferred", preferred)):
            if not isinstance(criteria, dict):
                raise ValueError(f"{role_key}.{level} must be a YAML mapping.")
            for field in ("speeches", "evaluations"):
                threshold = criteria.get(field, 0)
                if not isinstance(threshold, int) or threshold < 0:
                    raise ValueError(
                        f"{role_key}.{level}.{field} must be a non-negative integer."
                    )
            for field in ("roles", "any_roles"):
                role_values = criteria.get(field, [])
                if (
                    not isinstance(role_values, list)
                    or not all(item in ROLE_PROFILE_MAP for item in role_values)
                ):
                    raise ValueError(
                        f"{role_key}.{level}.{field} must list known role keys."
                    )
        guidelines[role_key] = DevelopmentGuideline(
            basic=dict(basic),
            preferred=dict(preferred),
        )

    return guidelines


def load_recommendation_settings(
    path: str | Path = "config/club.yaml",
) -> RecommendationSettings:
    raw = _load_club_config(path)
    raw_settings = raw.get("recommendations", {})
    if not isinstance(raw_settings, dict):
        raise ValueError("recommendations must be a YAML mapping.")

    def role_keys(name: str, default: tuple[str, ...]) -> tuple[str, ...]:
        values = raw_settings.get(name, list(default))
        if (
            not isinstance(values, list)
            or not all(isinstance(value, str) and value in ROLE_PROFILE_MAP for value in values)
        ):
            raise ValueError(f"recommendations.{name} must list known role keys.")
        return tuple(dict.fromkeys(values))

    display_limit = raw_settings.get("display_limit", 5)
    if not isinstance(display_limit, int) or display_limit <= 0:
        raise ValueError("recommendations.display_limit must be a positive integer.")
    recent_activity_days = raw_settings.get("recent_activity_days", 90)
    if not isinstance(recent_activity_days, int) or recent_activity_days < 0:
        raise ValueError(
            "recommendations.recent_activity_days must be a non-negative integer."
        )

    patterns = raw_settings.get(
        "excluded_member_name_patterns",
        [r"^(gast|guest)\b"],
    )
    if not isinstance(patterns, list) or not all(isinstance(pattern, str) for pattern in patterns):
        raise ValueError(
            "recommendations.excluded_member_name_patterns must list strings."
        )
    for pattern in patterns:
        try:
            re.compile(pattern, re.IGNORECASE)
        except re.error as exc:
            raise ValueError(
                f"Invalid excluded member name pattern {pattern!r}: {exc}"
            ) from exc

    return RecommendationSettings(
        default_role_keys=role_keys("default_role_keys", DEFAULT_ROLE_KEYS),
        supporting_role_keys=role_keys(
            "supporting_role_keys",
            DEFAULT_SUPPORTING_ROLE_KEYS,
        ),
        excluded_role_keys=role_keys("excluded_role_keys", ("president",)),
        excluded_member_name_patterns=tuple(patterns),
        display_limit=display_limit,
        recent_activity_days=recent_activity_days,
    )


def _meets_guideline(member_stats, criteria: dict[str, object]) -> bool:
    if member_stats.count("speaker") < criteria.get("speeches", 0):
        return False
    if member_stats.count("evaluator") < criteria.get("evaluations", 0):
        return False
    if any(
        member_stats.count(role_key) == 0
        for role_key in criteria.get("roles", [])
    ):
        return False
    any_roles = criteria.get("any_roles", [])
    if any_roles and not any(member_stats.count(role_key) > 0 for role_key in any_roles):
        return False
    return True


def _guideline_level(
    member_stats,
    guideline: DevelopmentGuideline,
) -> str | None:
    if not guideline.basic and not guideline.preferred:
        return "basic"
    if _meets_guideline(member_stats, guideline.preferred):
        return "preferred"
    if _meets_guideline(member_stats, guideline.basic):
        return "basic"
    return None


def _days_since_role(member_stats, role_key: str) -> int | None:
    last_date = member_stats.last_role_date(role_key)
    if last_date is None:
        return None
    return (member_stats.as_of_date - last_date).days


def _activity_category(member_stats, recent_activity_days: int) -> str:
    days_since_any_role = member_stats.days_since_last_role()
    if days_since_any_role is None:
        return "none"
    if days_since_any_role <= recent_activity_days:
        return "recent"
    return "less_recent"


def _days_since_relevant_role(
    member_stats,
    criteria: dict[str, object],
) -> int | None:
    role_keys = set(criteria.get("roles", [])) | set(criteria.get("any_roles", []))
    if "speeches" in criteria:
        role_keys.add("speaker")
    if "evaluations" in criteria:
        role_keys.add("evaluator")
    dates = [
        entry.date
        for entry in member_stats.role_entries
        if entry.role_key in role_keys
    ]
    if not dates:
        return None
    return (
        member_stats.as_of_date
        - max(date.fromisoformat(entry_date) for entry_date in dates)
    ).days


def _relevant_role_counts(
    member_stats,
    criteria: dict[str, object],
) -> tuple[tuple[str, int], ...]:
    counts: list[tuple[str, int]] = []
    if "speeches" in criteria:
        counts.append(("speeches", member_stats.count("speaker")))
    if "evaluations" in criteria:
        counts.append(("evaluations", member_stats.count("evaluator")))
    role_keys = set(criteria.get("roles", [])) | set(criteria.get("any_roles", []))
    counts.extend(
        (role_key, member_stats.count(role_key))
        for role_key in sorted(role_keys)
    )
    return tuple(counts)


def _upcoming_assignments(member_stats) -> tuple[str, ...]:
    return tuple(
        f"{entry.date} {entry.role}"
        for entry in sorted(
            member_stats.upcoming_role_entries,
            key=lambda entry: (entry.date, entry.role.casefold()),
        )
    )


def recommend_members_for_role(
    member_stats_list,
    role_key: str,
    *,
    excluded_member_names: set[str] | None = None,
    nearby_assignments: dict[str, tuple[str, ...]] | None = None,
    development_guidelines: dict[str, DevelopmentGuideline] | None = None,
    excluded_member_name_patterns: tuple[str, ...] = (),
    recent_activity_days: int | None = None,
) -> list[RoleRecommendation]:
    profile = ROLE_PROFILE_MAP[role_key]
    guidelines = development_guidelines or load_development_guidelines()
    if recent_activity_days is None:
        recent_activity_days = load_recommendation_settings().recent_activity_days
    guideline = guidelines.get(role_key, DevelopmentGuideline({}, {}))
    excluded_member_names = excluded_member_names or set()
    nearby_assignments = nearby_assignments or {}
    excluded_patterns = tuple(
        re.compile(pattern, re.IGNORECASE)
        for pattern in excluded_member_name_patterns
    )
    recommendations: list[RoleRecommendation] = []

    for member_stats in member_stats_list:
        if (
            not member_stats.member.is_active
            or member_stats.member.name in excluded_member_names
            or any(
                pattern.search(member_stats.member.name)
                for pattern in excluded_patterns
            )
        ):
            continue

        prior_role_count = member_stats.count(role_key)
        if prior_role_count:
            category = "rotation"
            guideline_level = None
            relevant_criteria = {"roles": [role_key]}
        else:
            guideline_level = _guideline_level(member_stats, guideline)
            if guideline_level is None:
                continue
            category = "development"
            relevant_criteria = guideline.preferred if guideline_level == "preferred" else guideline.basic

        recommendations.append(
            RoleRecommendation(
                member_name=member_stats.member.name,
                role_key=role_key,
                role_label=profile.label,
                category=category,
                guideline_level=guideline_level,
                prior_role_count=prior_role_count,
                days_since_any_role=member_stats.days_since_last_role(),
                days_since_same_role=_days_since_role(member_stats, role_key),
                days_since_relevant_role=_days_since_relevant_role(
                    member_stats,
                    relevant_criteria,
                ),
                relevant_role_counts=_relevant_role_counts(
                    member_stats,
                    relevant_criteria,
                ),
                upcoming_assignments=_upcoming_assignments(member_stats),
                nearby_assignments=nearby_assignments.get(
                    member_stats.member.name,
                    (),
                ),
                upcoming_same_role=any(
                    entry.role_key == role_key
                    for entry in member_stats.upcoming_role_entries
                ),
                activity_category=_activity_category(
                    member_stats,
                    recent_activity_days,
                ),
            )
        )

    return sorted(
        recommendations,
        key=lambda recommendation: (
            0 if recommendation.category == "rotation" else 1,
            (
                {"recent": 0, "less_recent": 1, "none": 2}[
                    recommendation.activity_category
                ],
                -(
                    recommendation.days_since_same_role
                    if recommendation.days_since_same_role is not None
                    else -1
                ),
            )
            if recommendation.category == "rotation"
            else (
                {"recent": 0, "less_recent": 1, "none": 2}[
                    recommendation.activity_category
                ],
                recommendation.guideline_level != "preferred",
            ),
            recommendation.member_name.casefold(),
        ),
    )


def build_role_recommendations(
    member_stats_list,
) -> dict[str, list[RoleRecommendation]]:
    guidelines = load_development_guidelines()
    return {
        profile.role_key: recommend_members_for_role(
            member_stats_list,
            profile.role_key,
            development_guidelines=guidelines,
            recent_activity_days=load_recommendation_settings().recent_activity_days,
        )
        for profile in ROLE_PROFILES
    }


def _nearby_assignments(
    meetings: list,
    meeting_index: int,
) -> dict[str, tuple[str, ...]]:
    assignments: dict[str, list[str]] = {}
    for nearby_index in (meeting_index - 1, meeting_index + 1):
        if 0 <= nearby_index < len(meetings):
            meeting = meetings[nearby_index]
            for entry in meeting.role_entries:
                assignments.setdefault(entry.member_name, []).append(
                    f"{meeting.date} {entry.role}"
                )
    return {
        member_name: tuple(sorted(values))
        for member_name, values in assignments.items()
    }


def build_meeting_recommendations(
    member_stats_list,
    meetings,
    *,
    as_of_date: date | None = None,
    meeting_date: date | None = None,
    role_keys: tuple[str, ...] | None = None,
    excluded_member_name_patterns: tuple[str, ...] = (),
) -> list[MeetingRecommendations]:
    """Build transparent experience and development lists for open roles."""
    current_date = as_of_date or date.today()
    all_meetings = sorted(meetings.values(), key=lambda meeting: meeting.date)
    upcoming_meetings = [
        meeting
        for meeting in all_meetings
        if date.fromisoformat(meeting.date) >= current_date
    ]
    if meeting_date is not None:
        upcoming_meetings = [
            meeting
            for meeting in upcoming_meetings
            if date.fromisoformat(meeting.date) == meeting_date
        ]
    meeting_indexes = {
        meeting.date: index for index, meeting in enumerate(all_meetings)
    }
    guidelines = load_development_guidelines()
    settings = load_recommendation_settings()
    recommendations_by_meeting: list[MeetingRecommendations] = []

    for meeting_index, meeting in enumerate(upcoming_meetings):
        assigned_by_role: dict[str, tuple[str, ...]] = {}
        open_slots: dict[str, int] = {}
        role_recommendations: dict[str, list[RoleRecommendation]] = {}
        assigned_names = {
            entry.member_name for entry in meeting.role_entries
        }
        nearby = _nearby_assignments(
            all_meetings,
            meeting_indexes[meeting.date],
        )

        profiles = (
            tuple(ROLE_PROFILE_MAP[role_key] for role_key in role_keys)
            if role_keys is not None
            else ROLE_PROFILES
        )
        for profile in profiles:
            assigned_members = tuple(
                sorted(
                    {
                        entry.member_name
                        for entry in meeting.role_entries
                        if entry.role_key == profile.role_key
                    }
                )
            )
            assigned_to_role = len(assigned_members)
            remaining_slots = profile.slots_per_meeting - assigned_to_role
            if remaining_slots <= 0:
                continue

            assigned_by_role[profile.role_key] = assigned_members
            open_slots[profile.role_key] = remaining_slots
            role_recommendations[profile.role_key] = recommend_members_for_role(
                member_stats_list,
                profile.role_key,
                excluded_member_names=assigned_names,
                nearby_assignments=nearby,
                development_guidelines=guidelines,
                excluded_member_name_patterns=excluded_member_name_patterns,
                recent_activity_days=settings.recent_activity_days,
            )

        recommendations_by_meeting.append(
            MeetingRecommendations(
                meeting_date=date.fromisoformat(meeting.date),
                role_recommendations=role_recommendations,
                assigned_members=assigned_by_role,
                open_slots=open_slots,
            )
        )

    return recommendations_by_meeting
