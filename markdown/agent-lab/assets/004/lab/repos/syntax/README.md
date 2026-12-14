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

The reasons behind the design, and the rules the code has to keep, are declared in the functions
and modules they apply to. The code is written in pact, which is Python 3.12 plus five statements
that may follow the docstring of a function or module (the installed `python` runs it directly):

| Statement | Meaning |
|---|---|
| `intent "..."` | why the code is like this |
| `effects database` | what the function touches, itself or through its calls; `effects none` is nothing |
| `requires cents > 0` | checked before every call |
| `ensures result >= 0` | checked after every call |
| `forbids marina.storage` | modules this module may not import, directly or indirectly |

`python -m pact check marina` (also run by `tests/test_rules.py`) checks imports and effects.
