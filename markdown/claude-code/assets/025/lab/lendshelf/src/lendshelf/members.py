"""Members and the limits their tier gives them."""

from lendshelf.models import Member, Tier

LOAN_LIMITS = {Tier.BASIC: 2, Tier.PLUS: 5, Tier.WORKSHOP: 10}
LOAN_DAYS = {Tier.BASIC: 7, Tier.PLUS: 14, Tier.WORKSHOP: 21}


class MemberRegistry:
    """Members keyed by id; emails are unique."""

    def __init__(self) -> None:
        self._members: dict[str, Member] = {}

    def add(self, member: Member) -> None:
        if member.member_id in self._members:
            raise ValueError(f"duplicate member id: {member.member_id}")

        if any(existing.email == member.email for existing in self._members.values()):
            raise ValueError(f"email already registered: {member.email}")

        self._members[member.member_id] = member

    def get(self, member_id: str) -> Member:
        try:
            return self._members[member_id]
        except KeyError:
            raise LookupError(f"no member with id {member_id}") from None

    def by_email(self, email: str) -> Member | None:
        wanted = email.lower()
        for member in self._members.values():
            if member.email.lower() == wanted:
                return member

        return None

    def all(self) -> list[Member]:
        return sorted(self._members.values(), key=lambda member: member.member_id)


def loan_limit(member: Member) -> int:
    """How many items the member may hold at once."""
    return LOAN_LIMITS[member.tier]


def loan_days(member: Member) -> int:
    """How long a loan lasts for this member."""
    return LOAN_DAYS[member.tier]
