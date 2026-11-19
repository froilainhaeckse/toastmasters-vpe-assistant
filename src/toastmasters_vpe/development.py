from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class MemberDevelopment:
    member_name: str
    join_date: date | None
    first_speech_date: date | None
    planned_first_speech_date: date | None
    first_evaluator_date: date | None
    first_tt_master_date: date | None
    first_toastmaster_date: date | None
    last_role_date: date | None
    total_roles: int


def build_member_development(member_stats_list) -> list[MemberDevelopment]:
    development = [
        MemberDevelopment(
            member_name=member_stats.member.name,
            join_date=member_stats.member.join_date,
            first_speech_date=member_stats.first_speech_date(),
            planned_first_speech_date=member_stats.first_upcoming_role_date("speaker"),
            first_evaluator_date=member_stats.first_role_date("evaluator"),
            first_tt_master_date=member_stats.first_role_date("table_topics_master"),
            first_toastmaster_date=member_stats.first_role_date("toastmaster"),
            last_role_date=member_stats.last_seen(),
            total_roles=len(member_stats.role_entries),
        )
        for member_stats in member_stats_list
        if member_stats.member.is_active
    ]
    return sorted(
        development,
        key=lambda item: (
            item.join_date is None,
            -item.join_date.toordinal() if item.join_date else 0,
            item.member_name.casefold(),
        ),
    )
