# Design decisions

Why the code is the way it is, and what has to stay true when it changes.

## marina/bank.py

### `debit_rows`

The bank reads this file by machine and rejects the whole batch when one amount isn't digits, a
point and two decimals, or when a reason is longer than 27 characters or has anything in it but
plain letters, digits and spaces.

Side effects: database

Ensures: all(re.fullmatch("[0-9]+[.][0-9][0-9]", row.split(";")[2]) for row in result)

Ensures: all(re.fullmatch("[A-Za-z0-9 ]{1,27}", row.split(";")[3]) for row in result)

## marina/crane.py

### `free_hours`

The crane's hydraulic pump overheats and locks out until the next morning after about six lifts,
which once left a boat hanging in the slings overnight. No day gets more than six lifts, however
many hours look empty.

Side effects: database

Ensures: len(result) <= LIFTS_PER_DAY

### `schedule`

The crane's inspection certificate rates the slings and jib for 12 tonnes. The insurer pays
nothing for a drop if the weight on the lift sheet was above that, so a heavier boat is never
scheduled.

Side effects: database

Ensures: result.weight_kg <= SAFE_LOAD_KG

### `fee`

Side effects: none

Requires: weight_kg > 0

Ensures: result > 0

### `complete`

The crane maker forbids lifting in wind above 11 m/s: a hull catches it like a sail and swings.
The foreman reads the masthead anemometer at the moment of the lift, and that reading decides,
not the forecast.

Side effects: database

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

The port authority's concession sets a floor: a night is never sold for less than 15.00,
whatever the boat, the season or the reduction. A price that would come out lower is raised to
15.00 a night.

Side effects: none

Requires: arrival < departure

Ensures: result.total_cents >= 1500 * result.nights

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

## marina/events.py

### `announce`

The harbour master has to publish a notice to shipping for more than 25 boats racing, and only
grants the permit on 30 days' notice. A large fleet is announced that early and with its permit
number, or not at all.

Side effects: database

### `corrected_seconds`

The regional sailing association scores its series with fractions of a second dropped, not
rounded, and has sent back club results that disagreed with its own by one second and swapped
two places.

Side effects: none

Requires: elapsed_seconds > 0 and handicap > 0

## marina/fuel.py

### `cost`

Side effects: none

Requires: grade in GRADES and decilitres > 0

### `room`

The environmental permit limits each underground tank to 95 percent of its volume, leaving room
for the fuel to expand on a hot day. A tank that overflowed through its vent once contaminated
the slipway.

Side effects: database

Ensures: result >= 0

### `sellable`

Water and sludge settle in the bottom 200 litres of each tank. A pump that drew from there once
filled a visitor's engine with it and the marina paid for the injectors, so that last part is
never sold.

Side effects: database

Ensures: result >= 0

### `dip`

Customs reconcile the books with the tank every quarter and treat unexplained fuel as sold
without duty. The books are never adjusted to match the stick; the reading is filed beside them
and the difference stays visible.

Side effects: database

## marina/gateway.py

### `_exchange`

The gateway accepts one connection at a time. A second one opened while the first is still busy
makes it reboot, and the pontoon has no power monitoring for two minutes. Requests go out one
after another, never in parallel.

Side effects: gateway

## marina/incidents.py

### `add`

A court gave the marina's log no weight after an entry had been rewritten following a
solicitor's letter. What was first written stays as it was; anything learnt later is a dated,
signed addition.

Side effects: database

### `awaiting_insurer`

The policy lets the insurer refuse a claim for injury, damage or fire that is notified more than
two days after it happened. The office needs each unreported one with its remaining days, also
after they have run out.

Side effects: database

## marina/insurance.py

### `record`

The port bylaw requires third-party cover of at least 1.5 million euros for every boat in the
harbour, raised after a fire spread along a pontoon. A policy with less is not filed, so that it
can never count as cover.

Side effects: database

Ensures: result.cover_euros >= MINIMUM_COVER_EUROS

### `expiring`

Insurers here take up to six weeks to issue a renewal certificate. Owners are chased 45 days
ahead, so that no boat lies uninsured while the paper is in the post.

Side effects: database

## marina/keys.py

### `issue`

The gate controller has 250 memory slots and, when one more is loaded, wipes the whole list and
lets nobody in. That happened on a regatta weekend, so no more than 250 fobs are ever live.

Side effects: database

### `report_lost`

A fob reported lost turned up in a burglar's pocket after it had been reactivated for its owner
who thought they had found it. A lost serial is blocked for good and is never issued again, to
anyone.

Side effects: database

### `controller_list`

Side effects: database

Ensures: len(result) <= CONTROLLER_SLOTS

### `deposits_held`

Side effects: database

Ensures: result >= 0

## marina/laundry.py

### `price`

Side effects: none

Requires: tokens > 0

Ensures: result > 0

### `start`

The town's noise bylaw bans machines in the harbour building from 22:00 to 07:00; the flats
above have complained to the council before, and a second fine closes the laundry. Nothing
starts in those hours.

Side effects: database

Ensures: result <= HOPPER_TOKENS

### `has_room`

The coin mechanism's hopper holds 40 tokens. A 41st wedges the chute and the maker's technician
has to come from the city to open it, so a full machine is emptied before anything else goes in.

Side effects: none

Requires: tokens >= 0

### `takings`

Side effects: database

Ensures: result >= 0

## marina/lockers.py

### `charge_month`

The office once ran the month twice after a printer jam and members were billed double; the
auditor made that a finding. A rental is charged at most once for a month, however often this is
run.

Side effects: database

Ensures: result >= 0

### `clear`

Under civil law what is left in a locker stays the holder's property until 60 days after written
notice. The marina was sued for skipping an outboard early, so no locker is cleared before then.

Side effects: database

## marina/maintenance.py

### `drop`

After a cleat tore out and injured someone, the surveyor asked for every report ever made about
that pontoon, also the ones judged not worth doing. A job nobody will do is closed with its
reason, never deleted.

Side effects: database

### `closed_pontoons`

The liability insurer covers falls on a pontoon only if it was roped off from the moment a
danger was reported. A pontoon with any open danger job counts as closed, however small the
fault looks.

Side effects: database

## marina/moorings.py

### `sound`

The insurer covers a boat breaking loose only if a diver checked the ground chain within the
last 365 days; a shackle worn through cost a yacht on the rocks. A buoy without such a check is
treated as unfit.

Side effects: none

### `let`

Each sinker was sized for a certain boat. A heavier or longer one drags it across the protected
seagrass in a blow, which the environment agency fines by the square metre, so a buoy only takes
a boat within both its limits.

Side effects: database

### `swing_radius_cm`

Side effects: none

Requires: boat_length_cm > 0 and chain_cm >= 0

## marina/newsletter.py

### `subscribe`

The anti-spam law puts the burden of proof on the sender: for every address the marina must show
when and how its owner agreed. A subscription without a stated source is refused.

Side effects: database

### `batches`

The mail provider silently drops a message with more than 50 recipients and marks the sender as
a spammer for a week. A list is always cut into groups of at most 50.

Side effects: none

Ensures: all(len(group) <= BATCH for group in result)

Ensures: sum(len(group) for group in result) == len(addresses)

### `with_footer`

Side effects: none

Ensures: result.endswith(FOOTER)

## marina/parking.py

### `normalise`

Side effects: none

Ensures: " " not in result

### `spaces_left`

Side effects: database

Ensures: result >= 0

### `issue`

The fire brigade approved the car park for 30 cars, beyond which their engine cannot get through
to the fuel dock. On no single day are there more than 30 valid permits.

Side effects: database

Ensures: result.first_day <= result.last_day

### `purge_plates`

Data protection law lets the marina keep number plates for 30 days after their purpose ends. An
auditor found three years of them once; older plates are blanked, while the permit itself stays
for the accounts.

Side effects: database

Ensures: result >= 0

## marina/port.py

### `overnight_report`

The port authority's terminal cuts every line at 48 characters and files a line that was cut as
a vessel not reported, which has cost the marina a fine before.

Side effects: database

Ensures: all(len(line) <= 48 for line in result)

## marina/rota.py

### `week_hours`

Side effects: database

Ensures: result >= 0

### `plan`

Working time law requires 11 hours of rest from one working day to the next and caps a week at
48 hours. The labour inspector reads the rota itself, so a shift that breaks either is not
written down at all.

Side effects: database

### `days_without_first_aider`

After a visitor was pulled from the water unconscious, the insurer made it a condition that a
certified first-aider is on site every day. The office has to see the uncovered days ahead of
time, including days with nobody planned at all.

Side effects: database

## marina/screens.py

### `gate_board`

The screen hangs on the public quay. It shows boats and berths and nothing about the people they
belong to.

Side effects: database

## marina/storage.py

### `contact`

Phone numbers are personal data, and the privacy officer reports how often each member's was
looked up. Every time a number is shown to someone, contact_log gets its own row, also when the
same member comes up twice in one list.

Side effects: database, contact_log

### `next_invoice_number`

The tax office checks a year's invoices for gaps. Every number that was handed out has to be on
file with its invoice for good, whatever happens to that invoice later, so a number is only
taken for an invoice that is about to be saved.

Side effects: database, invoice_numbers

### `save_invoice`

For ten years the tax office can ask for the stay behind an invoice. Once a booking has an
invoice, the booking stays in the database as well.

Side effects: database

## marina/stores.py

### `sellable_batches`

Selling a distress flare or lifejacket cartridge past its date is an offence under the
pyrotechnics rules, and a skipper may rely on it at sea. Out-of-date stock is not offered for
sale, even when it is all there is.

Side effects: database

Ensures: all(b.expires_on is None or b.expires_on >= day for b in result)

### `on_hand`

Side effects: database

Ensures: result >= 0

### `order_quantity`

The chandlery's wholesaler ships sealed cases only and charges a repacking fee larger than the
goods for a split one. An order is always a whole number of cases.

Side effects: none

Requires: case_size > 0

Ensures: result % case_size == 0

Ensures: result >= short

## marina/training.py

### `age_on`

Side effects: none

Requires: born_on <= day

Ensures: result >= 0

### `places`

The sailing federation accredits the school for at most three pupils to an instructor on the
water, and withdraws it for a year when an inspector counts more. Places follow from the
instructors rostered.

Side effects: none

Requires: planned.instructors > 0

### `enrol`

National licensing rules set a youngest age for each certificate, counted on the day of the
course and not on the day of enrolment. A child under it cannot be examined, so is not given a
place.

Side effects: database

## marina/visitors.py

### `ashore`

Side effects: database

Ensures: result >= 0

### `pass_price`

Side effects: none

Requires: 0 <= children < party

Ensures: result > 0

### `sign_in`

The fire officer's certificate for the clubhouse and quay allows 60 visitors at once, the number
that can get out past the fuel dock. A party that would take the total over 60 is turned away
whole.

Side effects: database

### `roll_call`

In a fire drill the brigade found nobody could say who was still on the quay. The muster list
names each party that has not signed out, with its size and boat, and leaves out those who left.

Side effects: database

### `takings`

Side effects: database

Ensures: result >= 0

### `forget`

Data protection law allows the visitor book's names to be kept for 90 days, the time within
which the police ask about a theft. After that the name is blanked and only the numbers remain
for the statistics.

Side effects: database

Ensures: result >= 0

## marina/waste.py

### `pump_out`

The shore tank holds 3000 litres and the pump has no float switch: it once carried on into the
overflow and sewage ran into the basin, closing the beach. A pump-out that would not fit is
refused before it starts.

Side effects: database

Ensures: result <= TANK_LITRES

### `collect`

Sewage is controlled waste: the water authority wants a licensed haulier's consignment ticket
for every litre that leaves the site. A collection without a ticket number is not recorded as
gone.

Side effects: database

### `liquid_total`

Side effects: database

Ensures: result >= 0

### `years_back`

Side effects: none

Requires: years >= 0

### `purge`

The port reception facilities rules let an inspector ask for waste declarations up to two years
back. Nothing younger than that is ever removed.

Side effects: database

Ensures: result >= 0

## marina/weather.py

### `level_for`

The harbour's storm plan, which the insurer signed off, is triggered by gusts and not by the
average wind: it was gusts that broke the lines in the losses it was written after. Warnings are
graded on the gust alone.

Side effects: none

Requires: gust_ms >= 0

### `correct`

After storm damage the insurer's assessor asks for the log as it was kept at the time, and an
altered entry voids the claim. A mistake is put right by a further entry that points at the old
one, which stays.

Side effects: database

### `lift_warnings`

Side effects: database

Ensures: result >= 0

## marina/wifi.py

### `new_code`

The office's thermal printer makes 0 and O, and 1 and I, look the same, and guests gave up after
three tries because the router then blocks their device. Codes leave those four characters out.

Side effects: none

Ensures: len(result) == CODE_LENGTH

Ensures: not set(result) & set("0O1I")

### `valid_until`

Side effects: none

Requires: days > 0

Ensures: result >= sold_on

### `sell`

The router stores at most 500 voucher codes and drops the oldest without a word when another is
added, cutting off a guest who has paid. No sale is made while 500 are still running.

Side effects: database

### `router_file`

Side effects: database

Ensures: len(result) <= ROUTER_CODES

### `takings`

Side effects: database

Ensures: result >= 0

## marina/winter.py

### `rows_for`

The hardstand is partly old infill: a survey gave each row its own bearing limit after a cradle
leg sank and a yacht leaned on its neighbour. A boat only stands in a row rated for its weight.

Side effects: none

Requires: weight_kg > 0

### `store`

A gas cylinder left aboard burst during a fire in another yard and the insurer now excludes the
whole hardstand if one is found. A boat is not stored until the yard has confirmed the gas is
off.

Side effects: database

### `months_started`

Side effects: none

Requires: first <= last

Ensures: result >= 1
