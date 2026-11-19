from __future__ import annotations

from dataclasses import dataclass
from datetime import date, timedelta


NEW_MEMBER_WINDOW_DAYS = 365


@dataclass(frozen=True)
class NewMemberProgress:
    member_name: str
    join_date: date
    first_speech_date: date | None
    planned_first_speech_date: date | None

    @property
    def has_done_first_speech(self) -> bool:
        return self.first_speech_date is not None


def build_new_member_progress(
    member_stats_list, as_of_date: date | None = None
) -> list[NewMemberProgress]:
    reference_date = as_of_date or date.today()
    cutoff = reference_date - timedelta(days=NEW_MEMBER_WINDOW_DAYS)
    progress = [
        NewMemberProgress(
            member_name=member_stats.member.name,
            join_date=member_stats.member.join_date,
            first_speech_date=member_stats.first_speech_date(),
            planned_first_speech_date=member_stats.first_upcoming_role_date("speaker"),
        )
        for member_stats in member_stats_list
        if member_stats.member.join_date is not None
        and cutoff <= member_stats.member.join_date <= reference_date
    ]
    return sorted(progress, key=lambda item: (item.join_date, item.member_name.casefold()))
