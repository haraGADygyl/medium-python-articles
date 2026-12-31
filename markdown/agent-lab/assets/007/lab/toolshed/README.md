# toolshed

The back office of a neighbourhood tool library: bookings, deposits, late fees and the waiting
list. Pure Python 3.12, no dependencies.

What members may do and what it costs them is written down in the members' handbook,
[`docs/handbook.md`](docs/handbook.md). This file describes the code.

- Money is in whole euro cents, days are `datetime.date`.
- Negative amounts, days or places are a `ValueError`. `BookingError` is a `ValueError` too.
- Functions never change the lists they are given.

## `toolshed.booking`

| | |
|---|---|
| `length_days(booking)` | how many days a booking covers |
| `conflicts(a, b)` | whether two bookings get in each other's way |
| `check(booking)` | raises `BookingError` if a booking can't be accepted, whatever else is booked |
| `add(bookings, new)` | the bookings with a new one at the end, or `BookingError` |
| `cancel(bookings, booking)` | the bookings with one of them marked as cancelled |
| `out_on(bookings, day)` | the bookings that cover a day, by tool name |

## `toolshed.deposit`

| | |
|---|---|
| `deposit(value_cents)` | the deposit for one tool |
| `needs_signature(value_cents)` | whether a second member has to sign |
| `total_deposit(values_cents)` | the deposit for tools borrowed together |
| `refund(deposit_cents, damage_cents)` | what goes back to the member |
| `shortfall(deposit_cents, damage_cents)` | the damage the deposit doesn't cover |

## `toolshed.fees`

| | |
|---|---|
| `days_late(due, returned)` | how many days late a loan came back |
| `late_fee(daily_cents, value_cents, days, supporter)` | the fee for a loan that many days late |
| `is_lost(days)` | whether a loan that late counts as lost |
| `total_owed(fees, paid_cents)` | what a member still owes, never below 0 |

## `toolshed.waitlist`

| | |
|---|---|
| `queue(requests, tool)` | the requests for a tool in the order they will be served |
| `next_offer(requests, tool, declined)` | the next request to get an offer, or `None` |
| `estimated_wait(place, loan_days)` | the longest wait in days for a place in the queue, from 1 |
| `offer_deadline(offered_at)` | the last moment an offer can be accepted |
| `is_expired(offered_at, now)` | whether an offer has run out |

## Development

```bash
python -m pytest
ruff check
```
