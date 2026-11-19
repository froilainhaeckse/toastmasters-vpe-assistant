from __future__ import annotations

import calendar
from dataclasses import dataclass, replace
from datetime import date


ROTATION_HIGH_DAYS = 180
ROTATION_MEDIUM_DAYS = 90
ENGAGEMENT_WINDOW_DAYS = 90
NEW_MEMBER_WINDOW_DAYS = 365
MAX_RECENT_ROLES = 3
LEADERSHIP_COOLDOWN_MEETINGS = 2


@dataclass(frozen=True)
class RoleProfile:
    role_key: str
    label: str
    slots_per_meeting: int = 1
    invitation_limit: int = 3
    minimum_total_roles: int = 0


@dataclass(frozen=True)
class SuitabilityScore:
    development_priority: int
    newcomer_priority: int
    rotation_priority: int
    engagement_adjustment: int
    inactivity_adjustment: int
    total_score: int


@dataclass(frozen=True)
class RoleRecommendation:
    member_name: str
    role_key: str
    role_label: str
    suitability_score: int
    scoring: SuitabilityScore
    total_roles: int
    prior_role_count: int
    days_since_any_role: int | None
    days_since_same_role: int | None
    recent_roles_90: int
    selection_basis: str
    rationale: str


@dataclass(frozen=True)
class MeetingRecommendations:
    meeting_date: date
    role_recommendations: dict[str, list[RoleRecommendation]]


ROLE_PROFILES: tuple[RoleProfile, ...] = (
    RoleProfile("general_evaluator", "General Evaluator", minimum_total_roles=5),
    RoleProfile("toastmaster", "Toastmaster", minimum_total_roles=5),
    RoleProfile("evaluator", "Evaluator", slots_per_meeting=3),
    RoleProfile("table_topics_master", "Table Topics Master", minimum_total_roles=2),
    RoleProfile("speaker", "Speaker", slots_per_meeting=3),
    RoleProfile("timer", "Timer", invitation_limit=2),
    RoleProfile("grammarian", "Grammarian", invitation_limit=2),
)

ROLE_PROFILE_MAP = {profile.role_key: profile for profile in ROLE_PROFILES}
LEADERSHIP_ROLE_KEYS = {"toastmaster", "general_evaluator"}


def _days_since_role(member_stats, role_key: str) -> int | None:
    matching_dates = [
        date.fromisoformat(entry.date)
        for entry in member_stats.role_entries
        if entry.role_key == role_key
    ]
    if not matching_dates:
        return None
    return (member_stats.as_of_date - max(matching_dates)).days


def _months_ago(reference_date: date, months: int) -> date:
    month_index = reference_date.month - 1 - months
    year = reference_date.year + (month_index // 12)
    month = (month_index % 12) + 1
    day = min(reference_date.day, calendar.monthrange(year, month)[1])
    return date(year, month, day)


def _has_role_since(member_stats, role_key: str, cutoff: date) -> bool:
    return any(
        entry.role_key == role_key and date.fromisoformat(entry.date) >= cutoff
        for entry in member_stats.role_entries
    )


def _has_leadership_role_since(member_stats, cutoff: date) -> bool:
    leadership_role_keys = {
        "toastmaster",
        "general_evaluator",
        "table_topics_master",
    }
    return any(
        entry.role_key in leadership_role_keys
        and date.fromisoformat(entry.date) >= cutoff
        for entry in member_stats.role_entries
    )


def _plural(count: int, singular: str, plural: str) -> str:
    return singular if count == 1 else plural


def _build_rationale(
    member_stats,
    profile: RoleProfile,
    scoring: SuitabilityScore,
    total_roles: int,
    prior_role_count: int,
    days_since_same_role: int | None,
) -> str:
    meeting_count = len(member_stats.meeting_dates())
    speech_count = member_stats.count("speaker")
    evaluator_count = member_stats.count("evaluator")

    if profile.role_key == "evaluator":
        readiness = (
            f"Hat bereits {speech_count} {_plural(speech_count, 'Rede', 'Reden')} "
            "gehalten und bringt damit eigene Rednerfahrung mit."
        )
    elif profile.role_key == "general_evaluator":
        readiness = (
            f"Hat bereits {evaluator_count} "
            f"{_plural(evaluator_count, 'Evaluation', 'Evaluationen')} übernommen "
            "und kann darauf aufbauend die Gesamtbewertung leiten."
        )
    elif profile.role_key == "toastmaster":
        readiness = (
            f"Hat {speech_count} {_plural(speech_count, 'Rede', 'Reden')} und "
            f"{evaluator_count} "
            f"{_plural(evaluator_count, 'Evaluation', 'Evaluationen')} "
            "übernommen und erfüllt damit die Voraussetzungen für die Moderation."
        )
    elif total_roles:
        readiness = (
            f"Hat bereits {total_roles} {_plural(total_roles, 'Rolle', 'Rollen')} "
            f"in {meeting_count} {_plural(meeting_count, 'Treffen', 'Treffen')} "
            "übernommen."
        )
    else:
        readiness = (
            "Ist ein aktives Mitglied, hat aber noch keine dokumentierte "
            "Teilnahmehistorie; Interesse und Verfügbarkeit bitte vorher klären."
        )

    if prior_role_count == 0:
        first_time = (
            f"Erstmals {profile.label}: ein klarer Entwicklungsschritt."
        )
    else:
        first_time = (
            f"Nicht erstmalig: {profile.label} bereits "
            f"{prior_role_count} Mal übernommen."
        )

    if days_since_same_role is None:
        similar_role_timing = "Letzte vergleichbare Rolle: bislang nie übernommen."
    else:
        similar_role_timing = (
            f"Letzte vergleichbare Rolle: vor {days_since_same_role} Tagen."
        )

    recent_roles = member_stats.roles_last_days(ENGAGEMENT_WINDOW_DAYS)
    activity_level = (
        f"Aktivität der letzten {ENGAGEMENT_WINDOW_DAYS} Tage: "
        f"{recent_roles} {_plural(recent_roles, 'Rolle', 'Rollen')}."
    )
    if recent_roles > MAX_RECENT_ROLES:
        activity_level += " Hohe aktuelle Auslastung wird berücksichtigt."

    return " ".join(
        (readiness, first_time, similar_role_timing, activity_level, _score_summary(scoring))
    )


def _score_summary(scoring: SuitabilityScore) -> str:
    score_summary = (
        "Eignungswert: "
        f"Entwicklung {scoring.development_priority}/3, "
        f"Neue Mitglieder {scoring.newcomer_priority}/3, "
        f"Rotation {scoring.rotation_priority}/2"
    )
    if scoring.engagement_adjustment:
        score_summary += (
            f", aktuelle Auslastung {scoring.engagement_adjustment} "
            f"(mehr als {MAX_RECENT_ROLES} Rollen in "
            f"{ENGAGEMENT_WINDOW_DAYS} Tagen)"
        )
    if scoring.inactivity_adjustment:
        score_summary += (
            f", fehlende aktuelle Aktivität {scoring.inactivity_adjustment} "
            f"(keine Rolle oder geplante Rolle in {ENGAGEMENT_WINDOW_DAYS} Tagen)"
        )
    score_summary += f", gesamt {scoring.total_score}."

    return score_summary


def _with_updated_score_summary(rationale: str, scoring: SuitabilityScore) -> str:
    return f"{rationale.rsplit(' Eignungswert:', 1)[0]} {_score_summary(scoring)}"


def _development_priority(member_stats, profile: RoleProfile, role_count: int) -> int:
    speaker_count = member_stats.count("speaker")
    evaluator_count = member_stats.count("evaluator")

    if profile.role_key == "evaluator" and role_count == 0 and speaker_count:
        return 3
    if (
        profile.role_key == "general_evaluator"
        and role_count == 0
        and evaluator_count >= 3
    ):
        return 3
    if (
        profile.role_key == "toastmaster"
        and role_count == 0
        and speaker_count
        and evaluator_count
    ):
        return 3
    if profile.role_key == "speaker" and role_count == 0:
        return 2
    if role_count == 0:
        return 2
    if role_count < 2:
        return 1
    return 0


def _newcomer_priority(member_stats) -> int:
    join_date = member_stats.member.join_date
    if join_date is None:
        return 0

    days_since_joining = (member_stats.as_of_date - join_date).days
    if not 0 <= days_since_joining <= NEW_MEMBER_WINDOW_DAYS:
        return 0
    if days_since_joining <= 90:
        return 3
    if days_since_joining <= 180:
        return 2
    return 1


def _rotation_priority(
    days_since_same_role: int | None,
) -> int:
    if days_since_same_role is None:
        return 0
    if days_since_same_role > ROTATION_HIGH_DAYS:
        return 2
    if days_since_same_role > ROTATION_MEDIUM_DAYS:
        return 1
    return 0


def recommend_members_for_role(
    member_stats_list,
    role_key: str,
    limit: int = 3,
    excluded_member_names: set[str] | None = None,
    adjacent_assigned_member_names: set[str] | None = None,
) -> list[RoleRecommendation]:
    profile = ROLE_PROFILE_MAP[role_key]
    recommendations: list[RoleRecommendation] = []
    excluded_member_names = excluded_member_names or set()

    for member_stats in member_stats_list:
        if (
            not member_stats.member.is_active
            or member_stats.member.name in excluded_member_names
        ):
            continue

        total_roles = len(member_stats.role_entries)
        is_recent_member = _newcomer_priority(member_stats) > 0
        if total_roles < profile.minimum_total_roles or (
            total_roles == 0 and not is_recent_member
        ):
            continue
        if (
            profile.role_key == "evaluator"
            and (
                member_stats.count("speaker") < 2
                or not _has_role_since(
                    member_stats,
                    "speaker",
                    _months_ago(member_stats.as_of_date, 24),
                )
            )
        ):
            continue
        if (
            profile.role_key == "toastmaster"
            and (
                member_stats.count("speaker") == 0
                or member_stats.count("evaluator") == 0
                or total_roles < 5
            )
        ):
            continue
        if (
            profile.role_key == "general_evaluator"
            and (
                member_stats.count("evaluator") < 3
                or total_roles < 5
                or not _has_leadership_role_since(
                    member_stats,
                    _months_ago(member_stats.as_of_date, 12),
                )
            )
        ):
            continue

        prior_role_count = member_stats.count(role_key)
        days_since_any_role = member_stats.days_since_last_role()
        days_since_same_role = _days_since_role(member_stats, role_key)
        recent_roles_90 = member_stats.roles_last_days(ENGAGEMENT_WINDOW_DAYS)
        development_priority = _development_priority(
            member_stats,
            profile,
            prior_role_count,
        )
        newcomer_priority = _newcomer_priority(member_stats)
        rotation_priority = _rotation_priority(
            days_since_same_role,
        )
        engagement_adjustment = -1 if recent_roles_90 > MAX_RECENT_ROLES else 0
        inactivity_adjustment = (
            -2
            if total_roles > 0
            and not member_stats.has_current_engagement(ENGAGEMENT_WINDOW_DAYS)
            else 0
        )
        scoring = SuitabilityScore(
            development_priority=development_priority,
            newcomer_priority=newcomer_priority,
            rotation_priority=rotation_priority,
            engagement_adjustment=engagement_adjustment,
            inactivity_adjustment=inactivity_adjustment,
            total_score=(
                development_priority
                + newcomer_priority
                + rotation_priority
                + engagement_adjustment
                + inactivity_adjustment
            ),
        )

        recommendations.append(
            RoleRecommendation(
                member_name=member_stats.member.name,
                role_key=role_key,
                role_label=profile.label,
                suitability_score=scoring.total_score,
                scoring=scoring,
                total_roles=total_roles,
                prior_role_count=prior_role_count,
                days_since_any_role=days_since_any_role,
                days_since_same_role=days_since_same_role,
                recent_roles_90=recent_roles_90,
                selection_basis="tier",
                rationale=_build_rationale(
                    member_stats,
                    profile,
                    scoring,
                    total_roles,
                    prior_role_count,
                    days_since_same_role,
                ),
            )
        )

    adjacent_assigned_member_names = adjacent_assigned_member_names or set()
    has_uncommitted_alternative = any(
        recommendation.member_name not in adjacent_assigned_member_names
        for recommendation in recommendations
    )
    if has_uncommitted_alternative:
        recommendations = [
            _apply_adjacent_meeting_adjustment(recommendation)
            if recommendation.member_name in adjacent_assigned_member_names
            else recommendation
            for recommendation in recommendations
        ]

    has_tier_a_or_b_candidate = any(
        recommendation.scoring.development_priority >= 2
        for recommendation in recommendations
    )
    if not has_tier_a_or_b_candidate:
        recommendations = [
            replace(
                recommendation,
                selection_basis="experience_fallback",
                rationale=(
                    f"{recommendation.rationale} Kein Kandidat erreicht "
                    "Entwicklungs-Tier A oder B; Auswahl nach Erfahrung und "
                    "anschließend niedriger aktueller Auslastung."
                ),
            )
            for recommendation in recommendations
        ]
        return sorted(
            recommendations,
            key=lambda item: (
                -item.scoring.inactivity_adjustment,
                -item.scoring.newcomer_priority,
                -item.total_roles,
                -item.prior_role_count,
                item.recent_roles_90,
                -(item.days_since_same_role if item.days_since_same_role is not None else -1),
                -(item.days_since_any_role if item.days_since_any_role is not None else -1),
                item.member_name.casefold(),
            ),
        )[:limit]

    return sorted(
        recommendations,
        key=lambda item: (
            -item.scoring.inactivity_adjustment,
            -item.scoring.development_priority,
            -item.scoring.newcomer_priority,
            -item.suitability_score,
            item.recent_roles_90,
            -(item.days_since_same_role if item.days_since_same_role is not None else -1),
            -(item.days_since_any_role if item.days_since_any_role is not None else -1),
            item.member_name.casefold(),
        ),
    )[:limit]


def _apply_adjacent_meeting_adjustment(
    recommendation: RoleRecommendation,
) -> RoleRecommendation:
    if recommendation.scoring.engagement_adjustment == -1:
        return recommendation

    scoring = SuitabilityScore(
        development_priority=recommendation.scoring.development_priority,
        newcomer_priority=recommendation.scoring.newcomer_priority,
        rotation_priority=recommendation.scoring.rotation_priority,
        engagement_adjustment=-1,
        inactivity_adjustment=recommendation.scoring.inactivity_adjustment,
        total_score=recommendation.scoring.total_score - 1,
    )
    rationale = _with_updated_score_summary(recommendation.rationale, scoring)
    rationale += " Bereits in einem benachbarten Treffen eingeteilt."
    return replace(
        recommendation,
        suitability_score=scoring.total_score,
        scoring=scoring,
        rationale=rationale,
    )


def build_role_recommendations(member_stats_list, limit_per_role: int = 3) -> dict[str, list[RoleRecommendation]]:
    return {
        profile.role_key: recommend_members_for_role(
            member_stats_list,
            profile.role_key,
            limit=limit_per_role,
        )
        for profile in ROLE_PROFILES
    }


def build_meeting_recommendations(
    member_stats_list,
    meetings,
    limit_per_role: int = 3,
    as_of_date: date | None = None,
) -> list[MeetingRecommendations]:
    """Build independent invitation lists for each open role in upcoming meetings."""
    current_date = as_of_date or date.today()
    upcoming_meetings = sorted(
        (
            meeting
            for meeting in meetings.values()
            if date.fromisoformat(meeting.date) >= current_date
        ),
        key=lambda meeting: meeting.date,
    )
    recommendations_by_meeting: list[MeetingRecommendations] = []
    leadership_assignments = {
        role_key: [
            {
                entry.member_name
                for entry in meeting.role_entries
                if entry.role_key == role_key
            }
            for meeting in upcoming_meetings
        ]
        for role_key in LEADERSHIP_ROLE_KEYS
    }
    meeting_assignments = [
        {entry.member_name for entry in meeting.role_entries}
        for meeting in upcoming_meetings
    ]

    for meeting_index, meeting in enumerate(upcoming_meetings):
        assigned_member_names = meeting_assignments[meeting_index].copy()
        role_recommendations: dict[str, list[RoleRecommendation]] = {}

        for profile in ROLE_PROFILES:
            assigned_to_role = sum(
                entry.role_key == profile.role_key
                for entry in meeting.role_entries
            )
            open_slots = profile.slots_per_meeting - assigned_to_role
            if open_slots <= 0:
                continue

            excluded_member_names = assigned_member_names.copy()
            if profile.role_key in LEADERSHIP_ROLE_KEYS:
                cooldown_start = max(
                    0,
                    meeting_index - LEADERSHIP_COOLDOWN_MEETINGS,
                )
                cooldown_end = meeting_index
                for nearby_assignments in leadership_assignments[profile.role_key][
                    cooldown_start:cooldown_end
                ]:
                    excluded_member_names.update(nearby_assignments)

            nearby_assignments = set()
            for nearby_index in (meeting_index - 1, meeting_index + 1):
                if 0 <= nearby_index < len(meeting_assignments):
                    nearby_assignments.update(meeting_assignments[nearby_index])

            role_recommendations[profile.role_key] = recommend_members_for_role(
                member_stats_list,
                profile.role_key,
                limit=min(limit_per_role, profile.invitation_limit),
                excluded_member_names=excluded_member_names,
                adjacent_assigned_member_names=nearby_assignments,
            )

        recommendations_by_meeting.append(
            MeetingRecommendations(
                meeting_date=date.fromisoformat(meeting.date),
                role_recommendations=role_recommendations,
            )
        )

    return recommendations_by_meeting