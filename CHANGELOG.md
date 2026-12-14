# Changelog

## 1.0.0 - 2026-12-14

Initial release.

* IFTA records audit over two CSV exports, mileage
  and fuel purchases: fleet MPG outside a configurable
  band (default under 4.0 or over 12.0), per-unit MPG
  outliers against the fleet median (default more
  than 25 percent away, at least 3 units), unit MPG
  outside the band, odometer gaps (default over 10
  miles) and overlaps per unit in date order, miles
  with no tractor fuel and fuel with no miles per
  unit, fuel rows missing mandatory receipt fields
  (seller name, seller address, fuel type, price,
  purchaser, with date, unit, and gallons under their
  own codes), duplicate fuel rows (same unit, date,
  gallons, vendor, with a differing price called out)
  and duplicate mileage rows, invalid and non-IFTA
  jurisdiction codes (AK, HI, DC, NT, NU, YT warn
  rather than error), reefer or auxiliary fuel marked
  by fuel type or note and excluded from tractor
  gallons, bulk fuel rows, liters suspected on a
  Canadian fill over the single-fill limit (default
  300 gallons, large-fill elsewhere), a deadhead
  heuristic warning when loaded miles equal total
  miles or every row is marked loaded, rows outside
  the chosen quarter, rows spanning multiple quarters
  with no quarter given, and bad data such as
  malformed rows, missing or invalid dates, units,
  jurisdictions, miles, gallons, odometer readings,
  and prices, plus price and total disagreement,
  unknown fuel types, and zero miles or gallons rows.
* A per-jurisdiction summary table (miles, tractor
  gallons, share of miles) for the quarterly return,
  a per-unit health table ranked riskiest first (risk
  score 10 per error, 3 per warning; HIGH 20+, MEDIUM
  6+), findings by code, findings grouped by code
  with capped examples, and a health score (100 minus
  100 per error and 20 per warning, divided by the
  total row count of both files, floored at 0).
* Three severities: errors, warnings, and notes.
  Fuel bought in a jurisdiction never driven in is
  legal, so it is a note and never affects the health
  score or the exit code. Miles in a jurisdiction
  with no fuel bought there is not flagged at all.
* Header aliases matched case-insensitively, with
  underscores and hyphens counting as spaces, for both
  files. Jurisdiction accepts a code in any case or a
  full state or province name. A missing optional
  column (odometer, or a receipt field column) warns
  once for the file instead of erroring on every row;
  a missing required column (date, unit, jurisdiction,
  miles or gallons) is a usage error.
* Judgment calls, all documented in the README edge
  cases: rows outside the quarter, later duplicates,
  and rows with unreadable or negative miles or
  gallons are excluded from totals and say so; reefer
  fuel is excluded from tractor gallons and MPG but
  reported separately; a row with an invalid or blank
  jurisdiction still counts toward fleet totals but
  not the per-jurisdiction table; an odometer end
  before its start is a rollover only from at least
  900,000 to at most 100,000; continuity checks skip
  rows excluded from totals; the deadhead check fires
  only on evidence inside the export and labels itself
  a heuristic. The tool carries no tax rates and
  computes no tax owed.
* Boundary rules: fleet MPG exactly at the band edges
  passes; an odometer gap of exactly --gap-miles
  passes; a fill of exactly --max-fill-gallons
  passes; a unit exactly --mpg-outlier-pct from the
  median passes; quarter first and last days are
  inside the quarter.
* Defensive date and number parsing (ISO 8601 plus
  common export forms; commas and dollar signs in
  numbers); a bad row is reported as a finding and
  never crashes the run. UTF-8 BOM headers and extra
  columns handled. One CSV can be read from stdin
  with "-".
* Findings carry a subject (unit, row, jurisdiction,
  or fleet), a check code, a severity, a source file,
  and a message; errors, warnings, and notes are
  counted in the summary.
* Text and --json output, --out file output,
  --quarter, --min-mpg, --max-mpg, --gap-miles,
  --mpg-outlier-pct, and --max-fill-gallons
  thresholds, --max-examples and --verbose finding
  caps, and a --check, --strict, and --fail-on CI
  gate that exits 1 on errors by default and on
  warnings with --strict or --fail-on warning. Notes
  never fail the run.
* Zero dependencies, Python 3.9 or newer.
