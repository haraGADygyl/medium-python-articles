# Design decisions

Why the code is the way it is, and what has to stay true when it changes.

## marina/domain/berths.py

This module also ships in the tablet app that staff use on the pontoons, which has no
storage.py, settings.py or gateway.py: importing one of them, even through another module, stops
it from starting. What it needs from them is passed in by the caller.

Must not import: marina.storage, marina.settings, marina.gateway

### `assign`

A boat in a berth that is too short or too shallow hits the pontoon or the bottom at low water,
and the marina pays for the hull. Every change of berth goes through this function, and the
caller refuses the change when the boat doesn't fit.

Side effects: none

Requires: fits(boat, berth)

## marina/domain/invoicing.py

This module also ships in the tablet app that staff use on the pontoons, which has no
storage.py, settings.py or gateway.py: importing one of them, even through another module, stops
it from starting. What it needs from them is passed in by the caller.

Must not import: marina.storage, marina.settings, marina.gateway

### `render`

The accountant's archive keeps a checksum of this text and recomputes it every quarter, so an
invoice has to render to exactly the same text for as long as it exists. The text depends on the
invoice alone, not on the date, on payments or on anything else that changes later.

Side effects: none

## marina/domain/metering.py

This module also ships in the tablet app that staff use on the pontoons, which has no
storage.py, settings.py or gateway.py: importing one of them, even through another module, stops
it from starting. What it needs from them is passed in by the caller.

Must not import: marina.storage, marina.settings, marina.gateway

### `billable_kwh`

The marina's resale permit only allows whole kWh to be charged, as the difference between the
two readings with their decimals cut off. The amount charged has to follow from that even where
a more exact usage is known or shown.

Side effects: none

Requires: start_tenths <= end_tenths

Ensures: result >= 0

### `power_cost`

Side effects: none

Ensures: result >= 0

## marina/domain/tariff.py

This module also ships in the tablet app that staff use on the pontoons, which has no
storage.py, settings.py or gateway.py: importing one of them, even through another module, stops
it from starting. What it needs from them is passed in by the caller.

Must not import: marina.storage, marina.settings, marina.gateway

### `quote`

Side effects: none

Requires: arrival < departure

Ensures: result.total_cents >= 0

## marina/domain/wallet.py

This module also ships in the tablet app that staff use on the pontoons, which has no
storage.py, settings.py or gateway.py: importing one of them, even through another module, stops
it from starting. What it needs from them is passed in by the caller.

Must not import: marina.storage, marina.settings, marina.gateway

### `credit`

Side effects: none

Requires: cents > 0

### `debit`

A wallet holds the member's own prepaid money, which the marina may not overdraw or take in
part. When the balance doesn't cover a charge, the wallet stays as it is and the whole charge
becomes an open item on the member's account.

Side effects: none

Requires: cents > 0

Ensures: result.balance >= 0

## marina/gateway.py

### `_exchange`

The gateway accepts one connection at a time. A second one opened while the first is still busy
makes it reboot, and the pontoon has no power monitoring for two minutes. Requests go out one
after another, never in parallel.

Side effects: gateway

### `read_many`

Side effects: gateway

Requires: len(meters) <= BATCH

## marina/storage.py

### `contact`

Phone numbers are personal data, and the privacy officer reports how often each member's was
looked up. Every time a number is shown to someone, contact_log gets its own row, also when the
same member comes up twice in one list.

Side effects: database, contact_log

### `next_invoice_number`

The tax office wants a year's invoice numbers without gaps. A number that was handed out and
never ends up on a saved invoice has to be explained in writing, so only take one for an invoice
that is about to be saved.

Side effects: database, invoice_numbers
