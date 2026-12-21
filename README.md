# ifta-fuel-doctor

[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://github.com/aamirtechs/ifta-fuel-doctor/blob/main/LICENSE) [![PRs Welcome](https://img.shields.io/badge/PRs-welcome-brightgreen.svg)](https://github.com/aamirtechs/ifta-fuel-doctor/issues)

A zero-dependency Python CLI that audits the two CSV
exports a small carrier already has, mileage and fuel
purchases, before the quarterly IFTA fuel tax return
is filed: fleet MPG outside a sane band, per-unit MPG
outliers against the fleet median, odometer gaps and
overlaps per unit, miles with no fuel and fuel with no
miles, fuel rows missing mandatory receipt fields,
duplicate fuel and mileage rows, invalid or non-IFTA
jurisdiction codes, reefer or auxiliary fuel mixed
into tractor gallons, liters that look like gallons
on a Canadian fill, bulk fuel mixed with retail, a
deadhead heuristic when only loaded miles appear to
be present, and a per-jurisdiction miles and gallons
summary table for the quarterly return.

Fleet platforms and filing services want the carrier's
live ELD and fuel card data, which a small
owner-operator often cannot justify. No free offline
checker audits the two CSVs the carrier already has,
so a missing receipt or an odometer gap is usually
found by an auditor, not by the carrier. This tool
does that check locally, with no account and no
network. It never computes tax owed and carries no
tax rates: it checks records, and the return itself
stays with the carrier or their preparer.

## Install

Requires Python 3.9 or newer. No dependencies beyond
the standard library.

```bash
pip install ifta-fuel-doctor
```

Or run it straight from the source checkout:

```bash
python3 ifta_fuel_doctor.py samples/mileage.csv samples/fuel.csv --quarter 2026Q4
```

## Input format

Two CSV files, each with a header row.

Mileage, one row per unit per jurisdiction segment:
`date`, `unit`, `jurisdiction`, `miles`,
`odometer_start`, `odometer_end`, and optionally
`loaded_miles`, `deadhead_miles`, and `miles_type`.
The first four columns are required; without odometer
columns the odometer checks are skipped with one
warning.

Fuel, one row per purchase: `date`, `unit`,
`jurisdiction`, `gallons`, `fuel_type`,
`price_per_gallon` or `total`, `vendor`,
`vendor_location`, `purchaser`, and optionally
`note`. The first four columns are required. The
rest are the mandatory receipt fields: a missing
column warns once for the file, and a blank cell on a
row is an error naming the missing fields.

Headers are matched case-insensitively, and
underscores and hyphens count as spaces, so
`Odometer Start`, `odometer_start`, and
`ODOMETER-START` all match. Aliases include `truck`
and `unit number` for unit, `state` and `province`
for jurisdiction, `total miles` for miles, `seller`
for vendor, `seller address` for vendor location,
`driver` for purchaser, and `ppg` for price per
gallon. Extra columns are ignored. A UTF-8 BOM
header is handled. One of the two files may be `-`
to read from stdin.

Jurisdiction accepts a two-letter code in any case
or a full state or province name (`Texas`, `Ontario`).
Dates accept ISO 8601 with or without a time, plus
common slash and month-name forms. Numbers accept
commas and a leading dollar sign.

## What it checks

Errors, the records that would not survive an audit
or numbers that cannot both be true:

| Code | Severity | Meaning |
| --- | --- | --- |
| `fleet-mpg-out-of-band` | error | Fleet MPG under `--min-mpg` (default 4.0) or over `--max-mpg` (default 12.0). |
| `miles-no-fuel` | error | A unit drove miles with no tractor fuel in the period. |
| `fuel-no-miles` | error | A unit bought tractor gallons with no miles in the period. |
| `missing-receipt-field` | error | A fuel row is missing seller name, seller address, fuel type, price, or purchaser. |
| `duplicate-fuel-row` | error | Same unit, date, gallons, and vendor as an earlier row; the later row is excluded from totals. |
| `duplicate-mileage-row` | error | Same unit, date, jurisdiction, miles, and odometer readings as an earlier row; excluded from totals. |
| `odometer-overlap` | error | A unit's next odometer start is before its previous end; miles may be double counted. |
| `odometer-end-before-start` | error | Odometer end before start, and not a plausible rollover. |
| `outside-quarter` | error | Row date outside the `--quarter` given; excluded from totals. |
| `invalid-jurisdiction` | error | Jurisdiction is not a US state or Canadian province code. |
| `missing-jurisdiction` | error | No jurisdiction on the row. |
| `missing-unit`, `missing-date`, `invalid-date` | error | No unit, no date, or an unreadable date. |
| `missing-miles`, `invalid-miles`, `negative-miles` | error | Miles absent, unreadable, or negative. |
| `missing-gallons`, `invalid-gallons`, `negative-gallons` | error | Gallons absent, unreadable, or negative. |
| `invalid-odometer` | error | An odometer reading is not a number. |
| `invalid-price`, `negative-price` | error | Price or total unreadable or negative. |
| `malformed-row` | error | A row has the wrong number of fields and was skipped. |

Warnings, patterns worth investigating before filing:

| Code | Severity | Meaning |
| --- | --- | --- |
| `unit-mpg-outlier` | warning | A unit's MPG is more than `--mpg-outlier-pct` (default 25) percent from the fleet median; needs at least 3 units. |
| `unit-mpg-out-of-band` | warning | A unit's MPG is outside the MPG band. |
| `odometer-gap` | warning | A unit's odometer jumps more than `--gap-miles` (default 10) between rows. |
| `odometer-rollover` | warning | Odometer read as rolling past 1,000,000; confirm it really rolled. |
| `incomplete-odometer` | warning | Only one odometer reading on the row. |
| `miles-odometer-mismatch` | warning | Miles disagree with the odometer span by more than 2 miles and 2 percent. |
| `reefer-fuel` | warning | Marked reefer or auxiliary; excluded from tractor gallons and MPG. |
| `bulk-fuel` | warning | Marked bulk; bulk and retail need separate records. |
| `liters-suspected` | warning | A Canadian fill over `--max-fill-gallons` (default 300) looks like liters recorded as gallons. |
| `large-fill` | warning | A single fill over `--max-fill-gallons` elsewhere. |
| `non-ifta-jurisdiction` | warning | AK, HI, DC, NT, NU, or YT; report separately, not on the IFTA return. |
| `deadhead-possibly-omitted` | warning | Total miles equal loaded miles, or every row is marked loaded; heuristic, not proof. |
| `multiple-quarters` | warning | Rows span more than one quarter and no `--quarter` was given. |
| `price-total-mismatch` | warning | Price times gallons disagrees with the total by more than a dollar. |
| `unknown-fuel-type` | warning | Fuel type is not a recognized fuel. |
| `zero-miles`, `zero-gallons` | warning | A row that records nothing moving or no fuel bought. |
| `missing-column`, `empty-file` | warning | An optional column or all rows are absent. |

Notes never affect the health score or the exit code:

| Code | Severity | Meaning |
| --- | --- | --- |
| `fuel-jurisdiction-not-driven` | note | Fuel bought in a jurisdiction with no miles driven there. That is legal; fuel is credited where it is bought. Confirm the receipts are real. |

The report also carries a per-jurisdiction table
(miles, tractor gallons, and share of miles, ready
to copy toward the quarterly return), a per-unit
health table ranked riskiest first (risk score 10 per
error, 3 per warning; HIGH 20+, MEDIUM 6+), findings
by code, findings grouped by code with capped
examples, and a health score: 100 minus 100 per error
and 20 per warning, divided by the total row count
of both files, floored at 0. Notes do not count.

## Usage

```bash
# Audit a quarter; exits 1 because the sample has errors
python3 ifta_fuel_doctor.py samples/mileage.csv samples/fuel.csv --quarter 2026Q4

# Clean records exit 0, even with --strict
python3 ifta_fuel_doctor.py samples/clean-mileage.csv samples/clean-fuel.csv --quarter 2026Q4 --strict

# Warnings only: exit 0 by default, 1 with --strict
python3 ifta_fuel_doctor.py samples/warnings-only-mileage.csv samples/warnings-only-fuel.csv --quarter 2026Q4 --strict

# JSON for a script, report to a file
python3 ifta_fuel_doctor.py mileage.csv fuel.csv --quarter 2026Q4 --json --out report.json

# Export all findings alongside the normal report
python3 ifta_fuel_doctor.py mileage.csv fuel.csv --quarter 2026Q4 --findings-out findings.csv

# Tighter MPG band for a fleet that knows its trucks
python3 ifta_fuel_doctor.py mileage.csv fuel.csv --min-mpg 5 --max-mpg 10
```

Flags: `--quarter 2026Q4` (also `2026-Q4`),
`--min-mpg`, `--max-mpg`, `--gap-miles`,
`--mpg-outlier-pct`, `--max-fill-gallons`, `--json`,
`--check`, `--strict`, `--fail-on error|warning|never`,
`--verbose`, `--max-examples`, `--out`, `--findings-out`, `--version`.

`--findings-out` writes a separate UTF-8 CSV with columns
`severity,code,source,subject,message` in text report order.
It includes every error, warning and note regardless of
`--max-examples`. A clean audit writes only the header.

Exit codes: 0 when no error is found (warnings fail
only with `--strict` or `--fail-on warning`; notes
never fail), 1 when the gate trips, 2 for a usage
error such as a missing file, a missing required
column, or a bad `--quarter` value.

## Sample output

The messy sample pair, 12 mileage rows and 12 fuel
rows with planted problems of most kinds:

```text
ifta-fuel-doctor 1.0.0
Mileage rows: 12  Fuel rows: 12  Units: 12  Jurisdictions: 5
Quarter: 2026Q4  MPG band: 4 to 12  Odometer gap limit: 10 miles
Total miles: 3270  Tractor gallons: 1015  Reefer gallons excluded: 40
Fleet MPG: 3.22  Median unit MPG: 6.67
Health score: 16/100
Errors: 18  Warnings: 11  Notes: 1

Per-jurisdiction summary (for the quarterly return):
code   jurisdiction                  miles    gallons   mile %
AK     Alaska (non-IFTA)               200         30      6.1
KS     Kansas                          900          0     27.5
OK     Oklahoma                        520         80     15.9
ON     Ontario                           0        400        0
TX     Texas                          1350        460     41.3

Per-unit health table (riskiest first):
unit            miles    gallons     mpg errors warnings score risk  
102               600        250     2.4      3        2    36 HIGH  
101              1470        180    8.17      3        1    33 HIGH  
106                 0         50       -      2        1    23 HIGH  
111                 0         45       -      2        0    20 HIGH  
109                 0         60       -      1        2    16 MEDIUM
107                 0        400       -      1        1    13 MEDIUM
103               900          0       -      1        0    10 MEDIUM
104                 0          0       -      1        0    10 MEDIUM
110                 0          0       -      1        0    10 MEDIUM
112                 0          0       -      1        0    10 MEDIUM
105               200         30    6.67      0        2     6 MEDIUM
108                 0          0       -      0        1     3 LOW   

Findings by code:
  fuel-no-miles x4
  outside-quarter x2
  non-ifta-jurisdiction x2
  invalid-jurisdiction x1
  negative-miles x1
  odometer-end-before-start x1
  missing-unit x1
  zero-miles x1
  invalid-miles x1
  duplicate-mileage-row x1
  odometer-gap x1
  duplicate-fuel-row x1
  missing-receipt-field x1
  liters-suspected x1
  reefer-fuel x1
  unknown-fuel-type x1
  bulk-fuel x1
  missing-jurisdiction x1
  missing-gallons x1
  fleet-mpg-out-of-band x1
  miles-no-fuel x1
  unit-mpg-out-of-band x1
  unit-mpg-outlier x1
  fuel-jurisdiction-not-driven x1
  deadhead-possibly-omitted x1

Findings:
[ERROR] fuel-no-miles x4
  unit 106: unit bought 50 tractor gallons with no miles in the period
  unit 107: unit bought 400 tractor gallons with no miles in the period
  unit 109: unit bought 60 tractor gallons with no miles in the period
  unit 111: unit bought 45 tractor gallons with no miles in the period
[ERROR] outside-quarter x2
  mileage row 8: date 2026-09-30 is outside 2026Q4 (2026-10-01 to 2026-12-31); row excluded from totals
  fuel row 11: date 2026-09-29 is outside 2026Q4 (2026-10-01 to 2026-12-31); row excluded from totals
[ERROR] duplicate-fuel-row x1
  fuel row 4: same unit, date, gallons, and vendor as fuel row 2; the price differs from the first copy, so check which receipt is real; later row excluded from totals
[ERROR] duplicate-mileage-row x1
  mileage row 13: same unit, date, jurisdiction, miles, and odometer readings as mileage row 2; later row excluded from totals
[ERROR] fleet-mpg-out-of-band x1
  fleet: fleet MPG is 3.22 (3270 miles / 1015 gallons), outside the 4 to 12 band; an auditor will ask why
[ERROR] invalid-jurisdiction x1
  mileage row 4: jurisdiction 'XX' is not a US state or Canadian province code
[ERROR] invalid-miles x1
  mileage row 12: miles 'abc' is not a number
[ERROR] miles-no-fuel x1
  unit 103: unit drove 900 miles with no tractor fuel in the period; bobtail, leased-on, and missing receipts all look like this
[ERROR] missing-gallons x1
  fuel row 13: no gallons on the row
[ERROR] missing-jurisdiction x1
  fuel row 12: no jurisdiction on the row; the miles or gallons cannot be assigned to a jurisdiction
[ERROR] missing-receipt-field x1
  fuel row 5: receipt is missing mandatory field(s): seller address, purchaser name
[ERROR] missing-unit x1
  mileage row 10: no unit number on the row
[ERROR] negative-miles x1
  mileage row 6: miles is -50; miles cannot be negative
[ERROR] odometer-end-before-start x1
  mileage row 6: odometer end 200550 is before start 200600
[WARNING] non-ifta-jurisdiction x2
  mileage row 9: AK (Alaska) is not an IFTA member jurisdiction; report it separately, not on the IFTA return
  fuel row 6: AK (Alaska) is not an IFTA member jurisdiction; report it separately, not on the IFTA return
[WARNING] bulk-fuel x1
  fuel row 10: marked as bulk fuel; bulk and retail fuel need separate records, do not mix them in one export
[WARNING] deadhead-possibly-omitted x1
  fleet: total miles equal loaded miles and no deadhead miles appear; IFTA miles include empty miles, so check whether deadhead was left out (heuristic, not proof)
[WARNING] liters-suspected x1
  fuel row 8: 400 gallons in ON is past the 300 gallon single-fill limit; this looks like liters recorded as gallons (about 105.7 gallons if so)
[WARNING] odometer-gap x1
  unit 101: odometer gap of 50 miles between mileage rows 2 and 3 (end 100650, next start 100700); unsupported miles are a common audit finding
[WARNING] reefer-fuel x1
  fuel row 9: marked as reefer or auxiliary fuel; excluded from tractor gallons and MPG, keep it out of the tractor return
[WARNING] unit-mpg-out-of-band x1
  unit 102: unit MPG is 2.4, outside the 4 to 12 band
[WARNING] unit-mpg-outlier x1
  unit 102: unit MPG 2.4 is 64% away from the fleet median 6.67; check for missing receipts or miles booked to the wrong unit
[WARNING] unknown-fuel-type x1
  fuel row 10: fuel type 'mystery juice' is not a recognized fuel; check the receipt
[WARNING] zero-miles x1
  mileage row 11: zero miles on the row; keep it only if the unit really did not move in TX
[NOTE] fuel-jurisdiction-not-driven x1
  jurisdiction ON: 400 gallons bought in ON (Ontario) with no miles driven there; that is legal, fuel is credited where it is bought, just confirm the receipts are real
```

The clean sample pair, 4 mileage rows and 4 fuel
rows, exits 0:

```text
ifta-fuel-doctor 1.0.0
Mileage rows: 4  Fuel rows: 4  Units: 2  Jurisdictions: 3
Quarter: 2026Q4  MPG band: 4 to 12  Odometer gap limit: 10 miles
Total miles: 2250  Tractor gallons: 345  Reefer gallons excluded: 0
Fleet MPG: 6.52  Median unit MPG: 6.53
Health score: 100/100
Errors: 0  Warnings: 0  Notes: 0

Per-jurisdiction summary (for the quarterly return):
code   jurisdiction                  miles    gallons   mile %
NM     New Mexico                      480         75     21.3
OK     Oklahoma                        520         80     23.1
TX     Texas                          1250        190     55.6

Per-unit health table (riskiest first):
unit            miles    gallons     mpg errors warnings score risk  
101              1170        180     6.5      0        0     0 LOW   
102              1080        165    6.55      0        0     0 LOW   

No findings. These records are clean.
```

The warnings-only pair (7 mileage rows, 7 fuel rows)
reports 0 errors, 4 warnings, health 95/100, and
exits 0 by default and 1 with `--strict`. The four
warnings are an odometer gap, a zero-miles row, a
reefer fill excluded from tractor gallons, and a
unit MPG outlier against the fleet median.

## Why these checks

Guides written for carriers facing an IFTA audit
keep naming the same record failures. FleetTax Desk
details the mandatory fuel receipt fields, odometer
continuity checks, and a punitive 4.00 MPG
reassessment for inadequate records, which is where
the default `--min-mpg 4.0` comes from.
FleetLegend reports missing fuel receipts as the
largest share of audit findings, ahead of
unsupported mileage, and FleetWorks lists deadhead
omitted, incomplete receipts, and bulk and retail
fuel mixed among the common reporting errors. Every
check above maps to one of those failure modes, run
on the exports before filing instead of after an
auditor asks.

Sources, checked 2026-12-14:
https://fleettax.windseed.app/guides/ifta-audit-recordkeeping-eld-fuel-receipt-checklist
https://fleetlegend.com/blog/ifta-audit-preparation-what-auditors-look-for
https://www.fleetworks.ai/resources/ifta-reporting-guide

## Edge cases and judgment calls

* Totals include only rows that can be trusted to
  belong: rows outside the chosen quarter, later
  duplicates, and rows with unreadable or negative
  miles or gallons are excluded and say so in their
  finding. Reefer and auxiliary fuel is excluded
  from tractor gallons and MPG but reported on its
  own line. A row with an invalid or blank
  jurisdiction still counts toward fleet miles or
  gallons, because the truck still drove and the
  fuel was still bought, but it cannot appear in the
  per-jurisdiction table.
* Fuel bought in a jurisdiction never driven in is
  legal, so it is a note, never an error. Miles in a
  jurisdiction with no fuel bought there is normal
  and is not flagged at all.
* The mandatory receipt fields split across codes:
  date, unit, and gallons have their own error
  codes, and `missing-receipt-field` lists the rest
  (seller name, seller address, fuel type, price,
  purchaser) in one finding per row. A whole missing
  column warns once for the file instead of erroring
  on every row.
* A duplicate fuel row is the same unit, date,
  gallons, and vendor. A different price on the
  second copy is called out in the message, because
  that is the case where one of the two receipts may
  be real and the other keyed twice.
* An odometer end before its start is read as a
  rollover only when the start is at least 900,000
  and the end at most 100,000. Anything else is an
  error. Continuity checks skip rows excluded from
  totals, so a duplicate or an out-of-quarter row
  cannot manufacture a gap or an overlap.
* Boundary rules are strict-greater or inclusive as
  labelled: fleet MPG exactly at `--min-mpg` or
  `--max-mpg` passes; an odometer gap of exactly
  `--gap-miles` passes; a fill of exactly
  `--max-fill-gallons` passes; a unit exactly
  `--mpg-outlier-pct` from the median passes; the
  first and last day of the quarter are inside it.
* The deadhead check is a heuristic and says so. It
  fires only when the export itself carries loaded
  miles equal to total miles with no deadhead, or
  marks every row loaded. With neither column it
  stays silent rather than guessing.
* A unit with miles and no fuel may be bobtail,
  leased on, or missing receipts; the tool cannot
  tell which, so the message names all three. The
  same honesty applies to the liters check: it
  reports what the gallons would be if the number
  were liters, and changes nothing.
* This tool checks records, not tax. It carries no
  jurisdiction tax rates and computes no tax owed
  or credit due.

## Development

```bash
python3 -m unittest discover -s tests
```

111 tests cover every check, the boundary cases
above, the three sample pairs, and the CLI exit
codes. Zero dependencies, Python 3.9 or newer.

## License

MIT. See [LICENSE](LICENSE).
