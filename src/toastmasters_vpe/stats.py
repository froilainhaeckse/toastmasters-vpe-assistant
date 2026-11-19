from datetime import date, timedelta


class MemberStats:
    def __init__(self, member, role_entries, as_of_date: date | None = None):
        self.member = member
        self.as_of_date = as_of_date or date.today()
        # Upcoming sign-ups are planning data, not participation history.
        self.role_entries = [
            entry
            for entry in role_entries
            if date.fromisoformat(entry.date) <= self.as_of_date
        ]
        self.upcoming_role_entries = [
            entry
            for entry in role_entries
            if date.fromisoformat(entry.date) > self.as_of_date
        ]

    def count(self, role_key: str) -> int:
        return sum(1 for e in self.role_entries if e.role_key == role_key)

    def has_role(self, role_key: str) -> bool:
        return any(entry.role_key == role_key for entry in self.role_entries)

    def has_upcoming_role(self) -> bool:
        return bool(self.upcoming_role_entries)

    def has_current_engagement(self, days: int) -> bool:
        return self.has_upcoming_role() or self.roles_last_days(days) > 0

    def role_dates(self, role_key: str) -> list[date]:
        return sorted(
            date.fromisoformat(entry.date)
            for entry in self.role_entries
            if entry.role_key == role_key
        )

    def first_role_date(self, role_key: str) -> date | None:
        dates = self.role_dates(role_key)
        if not dates:
            return None
        return dates[0]

    def last_role_date(self, role_key: str) -> date | None:
        dates = self.role_dates(role_key)
        if not dates:
            return None
        return dates[-1]

    def first_speech_date(self) -> date | None:
        return self.first_role_date("speaker")

    def first_upcoming_role_date(self, role_key: str) -> date | None:
        dates = sorted(
            date.fromisoformat(entry.date)
            for entry in self.upcoming_role_entries
            if entry.role_key == role_key
        )
        return dates[0] if dates else None

    def last_seen(self) -> date | None:
        if not self.role_entries:
            return None
        return date.fromisoformat(max(e.date for e in self.role_entries))

    def days_since_last_role(self) -> int | None:
        last = self.last_seen()
        if not last:
            return None
        return (self.as_of_date - last).days

    def roles_last_days(self, days: int) -> int:
        cutoff = self.as_of_date - timedelta(days=days)
        return sum(1 for e in self.role_entries if date.fromisoformat(e.date) >= cutoff)

    def distinct_role_keys(self) -> set[str]:
        return {entry.role_key for entry in self.role_entries}

    def meeting_dates(self) -> set[str]:
        return {entry.date for entry in self.role_entries}

    def meetings_last_days(self, days: int) -> int:
        cutoff = self.as_of_date - timedelta(days=days)
        return sum(1 for meeting_date in self.meeting_dates() if date.fromisoformat(meeting_date) >= cutoff)

    def has_done_first_speech(self) -> bool:
        return self.has_role("speaker")

    def has_done_evaluator(self) -> bool:
        return self.has_role("evaluator")

    def has_done_tmod(self) -> bool:
        return self.has_role("toastmaster")

    def has_done_tt_master(self) -> bool:
        return self.has_role("table_topics_master")


def inactivity_score(ms: MemberStats) -> float:
    days = ms.days_since_last_role()
    if days is None:
        return float("inf")
    return max(days, 0)


def build_member_stats(
    members, role_entries, as_of_date: date | None = None
) -> list[MemberStats]:
    grouped: dict[str, list] = {}
    for entry in role_entries:
        grouped.setdefault(entry.member_id, []).append(entry)

    return [
        MemberStats(member, grouped.get(member.id, []), as_of_date=as_of_date)
        for member in members
    ]
