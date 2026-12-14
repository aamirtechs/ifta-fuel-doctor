# Good first issues

Seeded issues for new contributors. File each one on
GitHub with the `good first issue` and `help wanted`
labels.

## 1. Export the per-jurisdiction table as CSV

Title: Write the per-jurisdiction summary to a CSV file

Description: Add a `--jurisdiction-out` flag that
writes the per-jurisdiction summary table
(jurisdiction, name, ifta, miles, gallons,
miles_share_pct) to a CSV file, one row per
jurisdiction in the same code order as the text
report, so the numbers can go straight into the
spreadsheet a carrier files from. The text report is
unchanged.

Difficulty: Easy

Acceptance criteria: with `--jurisdiction-out
table.csv` on the messy sample pair the file has a
header row plus 5 rows, AK first and TX last, with
the TX row reading 1350 miles and 460 gallons; on
the clean pair it has a header row plus 3 rows; a
test checks the row count, the order, and one full
row.

## 2. Export findings as CSV

Title: Write findings to a CSV file

Description: Add a `--findings-out` flag that writes
every finding (severity, code, source, subject,
message) to a CSV file in report order, errors first,
so a carrier can work through the list in a
spreadsheet and tick rows off. Notes are included,
because the legal-but-notable rows still want a
second look. The text report is unchanged.

Difficulty: Easy

Acceptance criteria: with `--findings-out
findings.csv` on the messy sample pair the file has
a header row plus 30 rows (18 errors, 11 warnings, 1
note); on the clean pair it has a header row only; a
test checks both counts and that the first data row
is an error.

## 3. Flag future-dated rows with --as-of

Title: Warn on rows dated after an --as-of date

Description: Add an `--as-of` flag taking a date such
as 2026-12-14, and a `future-date` warning for any
mileage or fuel row dated after it, because a
receipt or trip dated in the future is a keying error
that otherwise sails through every other check. Rows
dated exactly on the as-of date pass. Without
`--as-of`, nothing changes, so the sample counts are
untouched.

Difficulty: Easy

Acceptance criteria: a test builds its own CSV pair
with one row dated 2026-12-15 and checks the warning
fires with `--as-of 2026-12-14`, does not fire for a
row dated 2026-12-14, and does not fire without the
flag; a bad `--as-of` value exits 2; README documents
the flag and the check.

## 4. Print the worst unit in the summary header

Title: Name the riskiest unit on the summary line

Description: The per-unit table is ranked riskiest
first, but a carrier skimming the header block should
see the worst case without scrolling. Add a
`Riskiest unit: 102 (score 36, HIGH)` line right
after the errors and warnings line, taken from the
first per-unit entry. When every unit scores 0, the
line is omitted. JSON output is unchanged.

Difficulty: Easy

Acceptance criteria: the line appears for the messy
sample pair naming unit 102 with score 36; it is
absent for the clean pair; a test checks both cases.
