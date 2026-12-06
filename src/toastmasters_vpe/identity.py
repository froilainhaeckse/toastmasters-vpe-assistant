from __future__ import annotations

import re
import unicodedata
from collections import defaultdict
from dataclasses import dataclass
from typing import Iterable


_LEADING_ENUMERATION_RE = re.compile(r"^\s*\d+\s*(?:[.)\-:]\s*)?")
_TRAILING_STATUS_RE = re.compile(r"\s*[✓√✔☑]+\s*$")
_TRAILING_ENUMERATION_RE = re.compile(r"\s*,\s*\d+\s*$")


def normalize_member_name(name: str) -> str:
    """Return a clean display name without EasySpeak formatting artefacts."""
    normalized = unicodedata.normalize("NFKC", name)
    normalized = "".join(
        character
        for character in normalized
        if unicodedata.category(character) != "Cf"
    )
    normalized = normalized.replace("\xa0", " ")
    normalized = _LEADING_ENUMERATION_RE.sub("", normalized)
    normalized = _TRAILING_STATUS_RE.sub("", normalized)
    normalized = _TRAILING_ENUMERATION_RE.sub("", normalized)
    normalized = " ".join(normalized.split())
    return normalized.strip().strip('"')


def member_identity_key(name: str) -> str:
    """Return the case-insensitive fallback identity key for a member name."""
    return normalize_member_name(name).casefold()


def extract_easy_speak_id(href: str) -> str | None:
    """Extract EasySpeak's stable profile identifier from a profile URL."""
    unescaped = href.replace("&amp;", "&")
    match = re.search(
        r"[?&](?:u|id|user_id|member_id)=([^&#\"]+)",
        unescaped,
        re.IGNORECASE,
    )
    return match.group(1) if match else None


@dataclass(frozen=True)
class IdentityDiagnostics:
    records_processed: int = 0
    unique_identities: int = 0
    duplicate_records_consolidated: int = 0
    unresolved_identity_conflicts: int = 0
    unassociated_role_assignments: int = 0


def consolidate_members(
    members: Iterable["Member"],
) -> tuple[list["Member"], IdentityDiagnostics]:
    """Merge duplicate member records without fuzzy matching."""
    from .models import Member

    records = list(members)
    records_by_name: dict[str, list[Member]] = defaultdict(list)
    for member in records:
        records_by_name[member.identity_key].append(member)

    conflicting_names = {
        identity_key
        for identity_key, same_name_records in records_by_name.items()
        if len({member.easy_speak_id for member in same_name_records}) > 1
        and any(member.easy_speak_id for member in same_name_records)
    }

    groups: dict[tuple[str, str], list[Member]] = defaultdict(list)
    for index, member in enumerate(records):
        if member.identity_key in conflicting_names:
            group_key = (
                "easy_speak" if member.easy_speak_id else "ambiguous_name",
                member.easy_speak_id or f"{member.identity_key}:{index}",
            )
        elif member.easy_speak_id:
            group_key = ("easy_speak", member.easy_speak_id)
        else:
            group_key = ("name", member.identity_key)
        groups[group_key].append(member)

    consolidated: list[Member] = []
    duplicate_count = 0
    for group in groups.values():
        duplicate_count += max(len(group) - 1, 0)
        first = group[0]
        join_dates = [member.join_date for member in group if member.join_date]
        consolidated.append(
            Member(
                name=normalize_member_name(first.name),
                status=first.status,
                join_date=min(join_dates) if join_dates else None,
                easy_speak_id=next(
                    (
                        member.easy_speak_id
                        for member in group
                        if member.easy_speak_id
                    ),
                    None,
                ),
            )
        )

    return consolidated, IdentityDiagnostics(
        records_processed=len(records),
        unique_identities=len(consolidated),
        duplicate_records_consolidated=duplicate_count,
        unresolved_identity_conflicts=len(conflicting_names),
    )
