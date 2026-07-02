from datetime import date, timedelta


class MemberStats:
    def __init__(self, member, role_entries):
        self.member = member
        self.role_entries = role_entries

    def count(self, role_key: str) -> int:
        return sum(1 for e in self.role_entries if e.role_key == role_key)

    def last_seen(self) -> date | None:
        if not self.role_entries:
            return None
        return date.fromisoformat(max(e.date for e in self.role_entries))

    def days_since_last_role(self) -> int | None:
        last = self.last_seen()
        if not last:
            return None
        return max((date.today() - last).days, 0)

    def roles_last_days(self, days: int) -> int:
        cutoff = date.today() - timedelta(days=days)
        return sum(1 for e in self.role_entries if date.fromisoformat(e.date) >= cutoff)


def inactivity_score(ms: MemberStats) -> float:
    days = ms.days_since_last_role()
    if days is None:
        return float("inf")
    return max(days, 0)


def build_member_stats(members, role_entries) -> list[MemberStats]:
    grouped: dict[str, list] = {}
    for entry in role_entries:
        grouped.setdefault(entry.member_id, []).append(entry)

    return [MemberStats(member, grouped.get(member.id, [])) for member in members]
