"""Checking items out and back in."""

from datetime import date, timedelta

from lendshelf.catalog import Catalog
from lendshelf.members import MemberRegistry, loan_days, loan_limit
from lendshelf.models import Loan


class LoanError(Exception):
    """A checkout or return the rules do not allow."""


class LoanBook:
    """Every loan the library has made."""

    def __init__(self, catalog: Catalog, members: MemberRegistry) -> None:
        self._catalog = catalog
        self._members = members
        self._loans: dict[str, Loan] = {}
        self._next_number = 1

    def _new_id(self) -> str:
        loan_id = f"L{self._next_number:04d}"
        self._next_number += 1

        return loan_id

    def add_existing(self, loan: Loan) -> None:
        """Put a loan back, for example when loading saved data."""
        self._loans[loan.loan_id] = loan
        number = int(loan.loan_id.removeprefix("L"))
        self._next_number = max(self._next_number, number + 1)

    def checkout(self, item_id: str, member_id: str, today: date) -> Loan:
        item = self._catalog.get(item_id)
        member = self._members.get(member_id)
        if item not in self._catalog.lendable():
            raise LoanError(f"{item.name} cannot be lent in its condition ({item.condition})")

        if self.active_for_item(item_id) is not None:
            raise LoanError(f"{item.name} is already on loan")

        if len(self.active_for_member(member_id)) > loan_limit(member):
            raise LoanError(f"{member.name} has reached the loan limit")

        loan = Loan(
            loan_id=self._new_id(),
            item_id=item_id,
            member_id=member_id,
            start=today,
            due=today + timedelta(days=loan_days(member)),
        )
        self._loans[loan.loan_id] = loan

        return loan

    def return_item(self, loan_id: str, today: date) -> Loan:
        loan = self.get(loan_id)
        if not loan.is_active:
            raise LoanError(f"loan {loan_id} was already returned")

        if today < loan.start:
            raise LoanError("return date is before the loan started")

        loan.returned = today

        return loan

    def get(self, loan_id: str) -> Loan:
        try:
            return self._loans[loan_id]
        except KeyError:
            raise LookupError(f"no loan with id {loan_id}") from None

    def all(self) -> list[Loan]:
        return sorted(self._loans.values(), key=lambda loan: loan.loan_id)

    def active_for_member(self, member_id: str) -> list[Loan]:
        return [loan for loan in self.all() if loan.member_id == member_id and loan.is_active]

    def active_for_item(self, item_id: str) -> Loan | None:
        for loan in self.all():
            if loan.item_id == item_id and loan.is_active:
                return loan

        return None

    def overdue(self, today: date) -> list[Loan]:
        return [loan for loan in self.all() if loan.is_active and loan.due <= today]

    def history(self, member_id: str) -> list[Loan]:
        loans = [loan for loan in self.all() if loan.member_id == member_id]

        return sorted(loans, key=lambda loan: loan.start)
