from __future__ import annotations

from dataclasses import dataclass
from datetime import date


@dataclass(frozen=True)
class RadarContact:
    member_name: str
    category: str
    reason: str
    display_reason: str
    focus_reason: str


def _days_since(day: date | None) -> int:
    if day is None:
        return 0
    return max((date.today() - day).days, 0)


def build_contact_radar(member_stats_list) -> list[RadarContact]:
    category_order = {
        "Reaktivierung": 0,
        "Rollenfokus": 1,
        "Einstieg fördern": 2,
        "Nächster Schritt": 3,
        "Erfahrungsvielfalt fördern": 4,
        "Wertschätzung": 5,
    }
    contacts: list[tuple[RadarContact, tuple[int, int, str]]] = []

    for member_stats in member_stats_list:
        member = member_stats.member
        if not member.is_active:
            continue

        speech_count = member_stats.count("speaker")
        evaluator_count = member_stats.count("evaluator")
        total_roles = len(member_stats.role_entries)
        unique_roles = len(member_stats.distinct_role_keys())
        last_speech_date = member_stats.last_role_date("speaker")
        recent_meetings = member_stats.meetings_last_days(60)
        recent_roles = member_stats.roles_last_days(60)

        if last_speech_date is not None:
            days_since_last_speech = _days_since(last_speech_date)
        else:
            days_since_last_speech = None

        category: str | None = None
        reason: str | None = None
        display_reason: str | None = None
        focus_reason: str | None = None
        category_priority = 0

        if (
            days_since_last_speech is not None
            and days_since_last_speech > 120
            and not member_stats.has_upcoming_role()
        ):
            category = "Reaktivierung"
            reason = (
                f"letzte Rede am {last_speech_date.isoformat()}, "
                f"{speech_count} Reden insgesamt"
            )
            speech_label = "Rede" if speech_count == 1 else "Reden"
            display_reason = f"letzte Rede {last_speech_date.strftime('%d.%m.%Y')} ({speech_count} {speech_label})"
            focus_reason = f"{days_since_last_speech} Tage seit letzter Rede"
            category_priority = days_since_last_speech
        elif speech_count == 0 and total_roles >= 2:
            category = "Rollenfokus"
            reason = (
                f"{total_roles} Rollen in {unique_roles} Bereichen, "
                "aber noch keine Rede"
            )
            display_reason = f"{total_roles} Rollen, noch keine Rede"
            focus_reason = f"{total_roles} Rollen, keine Rede"
            category_priority = total_roles
        elif speech_count == 0:
            category = "Einstieg fördern"
            reason = "noch keine Rede übernommen"
            display_reason = "noch keine Rede"
            focus_reason = f"{len(member_stats.meeting_dates())} Treffen, noch keine Rede"
            category_priority = len(member_stats.meeting_dates())
        elif member_stats.has_done_first_speech() and not member_stats.has_done_evaluator():
            category = "Nächster Schritt"
            reason = "nächster Meilenstein: erste Evaluation übernehmen"
            display_reason = "erste Evaluation übernehmen"
            milestone_days = _days_since(member_stats.first_speech_date())
            focus_reason = f"erste Rede vor {milestone_days} Tagen, keine Evaluation"
            category_priority = milestone_days
        elif member_stats.has_done_evaluator() and not member_stats.has_done_tt_master():
            category = "Nächster Schritt"
            reason = "nächster Meilenstein: Table Topics Master ausprobieren"
            display_reason = "Table Topics Master ausprobieren"
            milestone_days = _days_since(member_stats.first_role_date("evaluator"))
            focus_reason = f"erste Evaluation vor {milestone_days} Tagen, kein TT Master"
            category_priority = milestone_days
        elif member_stats.has_done_tt_master() and not member_stats.has_done_tmod():
            category = "Nächster Schritt"
            reason = "nächster Meilenstein: Toastmaster des Abends übernehmen"
            display_reason = "Toastmaster des Abends übernehmen"
            milestone_days = _days_since(member_stats.first_role_date("table_topics_master"))
            focus_reason = f"TT Master vor {milestone_days} Tagen, kein TMOD"
            category_priority = milestone_days
        elif evaluator_count == 0:
            category = "Erfahrungsvielfalt fördern"
            reason = f"{speech_count} Reden, aber noch nie Evaluator"
            display_reason = f"{speech_count} Reden, noch nie Evaluator"
            focus_reason = f"{speech_count} Reden, noch nie Evaluator"
        elif recent_meetings >= 3 or recent_roles >= 4:
            category = "Wertschätzung"
            reason = (
                f"sehr aktiv zuletzt: {recent_meetings} Treffen "
                f"und {recent_roles} Rollen in 60 Tagen"
            )
            display_reason = f"{recent_meetings} Treffen, {recent_roles} Rollen in 60 Tagen"
            focus_reason = f"{recent_meetings} Treffen und {recent_roles} Rollen in 60 Tagen"

        if category is None or reason is None or display_reason is None or focus_reason is None:
            continue

        contacts.append(
            (
                RadarContact(
                    member_name=member.name,
                    category=category,
                    reason=reason,
                    display_reason=display_reason,
                    focus_reason=focus_reason,
                ),
                (category_order[category], -category_priority, member.name.casefold()),
            )
        )

    return [contact for contact, _ in sorted(contacts, key=lambda item: item[1])]
