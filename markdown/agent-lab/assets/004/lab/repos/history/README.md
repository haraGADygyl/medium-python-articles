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

The reasons behind the design, and the rules the code has to keep, are in the messages of the
commits that added the files (`git log`, `git blame`).
