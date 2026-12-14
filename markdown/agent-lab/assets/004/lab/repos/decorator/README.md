# marina

The office software of a small marina: berths, bookings, shore power, invoices and members'
prepaid wallets. Python 3.12, standard library only, data in SQLite (`MARINA_DB`, default
`marina.db`). Amounts are in cents, lengths in centimetres, meter readings in tenths of a kWh.

    python -m marina book Petrel 2026-05-01 2026-05-04
    python -m marina close-day
    python -m marina --help

| Where | What |
|---|---|
| `marina/domain/` | prices, power, berths, wallets, invoices |
| `marina/storage.py` | the database |
| `marina/gateway.py` | the power meters on the pontoon |
| `marina/seasons.py`, `marina/text.py` | the calendar, and how things are written |
| `marina/service.py` | what the office does, one function per task |
| `marina/cli.py` | the command line |

`MARINA_TODAY=2026-05-04` fixes the date. Run the tests with `python -m pytest`.

The reasons behind the design, and the rules the code has to keep, are declared on the functions
and modules they apply to, with the `pact` library (installed):

| Declaration | Meaning |
|---|---|
| `@intent("...")`, `__intent__` | why the code is like this |
| `@effects("database")` | what the function touches, itself or through its calls; `@effects()` is nothing |
| `@requires(lambda cents: cents > 0)` | checked before every call |
| `@ensures(lambda result: result >= 0)` | checked after every call |
| `__forbids__ = ("marina.storage",)` | modules this module may not import, directly or indirectly |

`python -m pact check marina` (also run by `tests/test_rules.py`) checks imports and effects.
