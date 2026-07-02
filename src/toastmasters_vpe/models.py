from __future__ import annotations

import uuid
from dataclasses import dataclass, field
from datetime import date as Date

_NS = uuid.UUID("a1b2c3d4-e5f6-7890-abcd-ef1234567890")


def _stable_id(*parts: str) -> str:
    return str(uuid.uuid5(_NS, "|".join(parts)))


@dataclass
class Member:
    name: str
    status: str = "Active Member"
    join_date: Date | None = None

    @property
    def id(self) -> str:
        return _stable_id(self.name)

    @property
    def is_active(self) -> bool:
        return self.status != "Inactive Member"


@dataclass
class RoleEntry:
    date: str        # ISO YYYY-MM-DD
    role: str        # display name from easySpeak
    role_key: str    # canonical key from ROLE_MAP
    member_name: str

    @property
    def id(self) -> str:
        return _stable_id(self.date, self.role, self.member_name)

    @property
    def member_id(self) -> str:
        return _stable_id(self.member_name)


@dataclass
class Meeting:
    date: str
    role_entries: list[RoleEntry] = field(default_factory=list)

    def add_role(self, entry: RoleEntry) -> None:
        self.role_entries.append(entry)

    @property
    def members(self) -> list[str]:
        return list({e.member_name for e in self.role_entries})
