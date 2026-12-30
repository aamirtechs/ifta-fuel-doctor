"""Tests for ifta_fuel_doctor."""

import csv
import io
import json
import os
import sys
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from datetime import date

sys.path.insert(0, os.path.join(os.path.dirname(__file__),
                                ".."))

import ifta_fuel_doctor as doctor

SAMPLES = os.path.join(os.path.dirname(__file__), "..",
                       "samples")

M_HEADER = ("date,unit,jurisdiction,miles,"
            "odometer_start,odometer_end,loaded_miles,"
            "deadhead_miles,miles_type")
F_HEADER = ("date,unit,jurisdiction,gallons,fuel_type,"
            "price_per_gallon,total,vendor,"
            "vendor_location,purchaser,note")


def mrow(**overrides):
    row = {
        "date": "2026-10-05", "unit": "101",
        "jurisdiction": "TX", "miles": "650",
        "odo_start": "100000", "odo_end": "100650",
        "loaded": "", "deadhead": "", "mtype": "",
    }
    row.update(overrides)
    order = ["date", "unit", "jurisdiction", "miles",
             "odo_start", "odo_end", "loaded",
             "deadhead", "mtype"]
    return ",".join(str(row[key]) for key in order)


def frow(**overrides):
    row = {
        "date": "2026-10-05", "unit": "101",
        "jurisdiction": "TX", "gallons": "100",
        "fuel_type": "diesel", "price": "3.50",
        "total": "350.00", "vendor": "Pilot",
        "location": "1200 I-35 Dallas TX",
        "purchaser": "Amir Hussain", "note": "",
    }
    row.update(overrides)
    order = ["date", "unit", "jurisdiction", "gallons",
             "fuel_type", "price", "total", "vendor",
             "location", "purchaser", "note"]
    cells = []
    for key in order:
        value = str(row[key])
        if "," in value:
            value = '"%s"' % value
        cells.append(value)
    return ",".join(cells)


def audit(mrows=None, frows=None, **opt_overrides):
    opts = doctor.default_opts()
    opts.update(opt_overrides)
    mtext = M_HEADER + "\n" + "\n".join(
        mrows if mrows is not None else [mrow()]) + "\n"
    ftext = F_HEADER + "\n" + "\n".join(
        frows if frows is not None else [frow()]) + "\n"
    return doctor.audit_texts(mtext, ftext, opts)


def codes(findings):
    return [item.code for item in findings]


def q4():
    return {"quarter": (2026, 4)}


class TestParsingHelpers(unittest.TestCase):
    def test_parse_date_iso(self):
        self.assertEqual(doctor.parse_date("2026-10-05"),
                         date(2026, 10, 5))

    def test_parse_date_with_time(self):
        self.assertEqual(
            doctor.parse_date("2026-10-05T09:30:00Z"),
            date(2026, 10, 5))

    def test_parse_date_slash(self):
        self.assertEqual(doctor.parse_date("10/05/2026"),
                         date(2026, 10, 5))

    def test_parse_date_invalid(self):
        self.assertIsNone(doctor.parse_date("not a date"))

    def test_parse_date_blank(self):
        self.assertIsNone(doctor.parse_date("  "))

    def test_parse_number_commas_and_dollar(self):
        self.assertEqual(doctor.parse_number("$1,234.50"),
                         1234.50)

    def test_parse_number_invalid(self):
        self.assertIsNone(doctor.parse_number("abc"))

    def test_jurisdiction_code_lowercase(self):
        self.assertEqual(
            doctor.normalize_jurisdiction("tx"), "TX")

    def test_jurisdiction_full_name(self):
        self.assertEqual(
            doctor.normalize_jurisdiction("Texas"), "TX")

    def test_jurisdiction_province_name(self):
        self.assertEqual(
            doctor.normalize_jurisdiction("Ontario"),
            "ON")

    def test_jurisdiction_invalid_kept(self):
        self.assertEqual(
            doctor.normalize_jurisdiction("XX"), "XX")

    def test_jurisdiction_blank(self):
        self.assertEqual(doctor.normalize_jurisdiction(""),
                         "")

    def test_parse_quarter_plain(self):
        self.assertEqual(doctor.parse_quarter("2026Q4"),
                         (2026, 4))

    def test_parse_quarter_hyphen_lower(self):
        self.assertEqual(doctor.parse_quarter("2026-q1"),
                         (2026, 1))

    def test_parse_quarter_invalid(self):
        self.assertIsNone(doctor.parse_quarter("2026Q5"))
        self.assertIsNone(doctor.parse_quarter("Q4"))

    def test_quarter_bounds_q4(self):
        self.assertEqual(doctor.quarter_bounds((2026, 4)),
                         (date(2026, 10, 1),
                          date(2026, 12, 31)))

    def test_quarter_bounds_q1(self):
        self.assertEqual(doctor.quarter_bounds((2026, 1)),
                         (date(2026, 1, 1),
                          date(2026, 3, 31)))

    def test_header_aliases(self):
        mtext = ("Trip Date,Truck Number,State,"
                 "Total Miles,Odo Start,Odo End\n"
                 "2026-10-05,101,TX,650,100000,100650\n")
        ftext = ("Purchase Date,Unit Number,Province,"
                 "Gallons Purchased,Fuel,PPG,Amount,"
                 "Seller,Seller Address,Driver\n"
                 "2026-10-05,101,TX,100,diesel,3.50,"
                 "350,Pilot,Dallas TX,Amir\n")
        summary, findings = doctor.audit_texts(
            mtext, ftext, doctor.default_opts())
        self.assertEqual(summary["errors"], 0)
        self.assertEqual(summary["warnings"], 0)

    def test_bom_header(self):
        summary, _ = doctor.audit_texts(
            "\ufeff" + M_HEADER + "\n" + mrow() + "\n",
            F_HEADER + "\n" + frow() + "\n",
            doctor.default_opts())
        self.assertEqual(summary["mileage_rows"], 1)

    def test_malformed_row(self):
        summary, findings = audit(
            mrows=[mrow(), "2026-10-06,101,TX"])
        self.assertIn("malformed-row", codes(findings))
        self.assertEqual(summary["mileage_rows"], 1)

    def test_missing_essential_column_raises(self):
        with self.assertRaises(ValueError):
            doctor.parse_mileage_text("date,unit\n"
                                      "2026-10-05,101\n")

    def test_empty_file_raises(self):
        with self.assertRaises(ValueError):
            doctor.parse_fuel_text("")

    def test_header_only_warns_empty(self):
        summary, findings = audit(mrows=[], frows=[])
        self.assertEqual(codes(findings).count(
            "empty-file"), 2)
        self.assertEqual(summary["errors"], 0)


class TestMileageChecks(unittest.TestCase):
    def test_clean_default(self):
        summary, findings = audit()
        self.assertEqual(findings, [])
        self.assertEqual(summary["fleet_mpg"], 6.5)
        self.assertEqual(summary["health_score"], 100)

    def test_missing_date(self):
        _, findings = audit(mrows=[mrow(date="")])
        self.assertIn("missing-date", codes(findings))

    def test_invalid_date(self):
        _, findings = audit(mrows=[mrow(date="soon")])
        self.assertIn("invalid-date", codes(findings))

    def test_missing_unit(self):
        _, findings = audit(mrows=[mrow(unit="")])
        self.assertIn("missing-unit", codes(findings))

    def test_missing_jurisdiction(self):
        _, findings = audit(mrows=[mrow(jurisdiction="")])
        self.assertIn("missing-jurisdiction",
                      codes(findings))

    def test_invalid_jurisdiction(self):
        _, findings = audit(
            mrows=[mrow(jurisdiction="XX")])
        self.assertIn("invalid-jurisdiction",
                      codes(findings))

    def test_non_ifta_jurisdiction_warns(self):
        _, findings = audit(
            mrows=[mrow(jurisdiction="AK")],
            frows=[frow(jurisdiction="AK")])
        self.assertEqual(codes(findings).count(
            "non-ifta-jurisdiction"), 2)
        self.assertTrue(all(
            f.severity == "warning" for f in findings))

    def test_canadian_province_ok(self):
        summary, findings = audit(
            mrows=[mrow(jurisdiction="ON")],
            frows=[frow(jurisdiction="ON")])
        self.assertEqual(findings, [])

    def test_missing_miles(self):
        _, findings = audit(mrows=[mrow(miles="")])
        self.assertIn("missing-miles", codes(findings))

    def test_invalid_miles(self):
        _, findings = audit(mrows=[mrow(miles="abc")])
        self.assertIn("invalid-miles", codes(findings))

    def test_negative_miles(self):
        _, findings = audit(mrows=[mrow(miles="-5")])
        self.assertIn("negative-miles", codes(findings))

    def test_zero_miles_warns(self):
        _, findings = audit(mrows=[
            mrow(miles="0", odo_end="100000")])
        self.assertIn("zero-miles", codes(findings))

    def test_invalid_odometer(self):
        _, findings = audit(mrows=[mrow(odo_start="x")])
        self.assertIn("invalid-odometer", codes(findings))

    def test_incomplete_odometer(self):
        _, findings = audit(mrows=[mrow(odo_end="")])
        self.assertIn("incomplete-odometer",
                      codes(findings))

    def test_odometer_end_before_start(self):
        _, findings = audit(mrows=[
            mrow(odo_start="100650", odo_end="100000")])
        self.assertIn("odometer-end-before-start",
                      codes(findings))

    def test_odometer_rollover(self):
        _, findings = audit(
            mrows=[mrow(miles="650", odo_start="999700",
                        odo_end="350")],
            frows=[frow()])
        self.assertIn("odometer-rollover",
                      codes(findings))
        self.assertNotIn("odometer-end-before-start",
                         codes(findings))

    def test_miles_odometer_mismatch(self):
        _, findings = audit(mrows=[mrow(miles="100")])
        self.assertIn("miles-odometer-mismatch",
                      codes(findings))

    def test_miles_odometer_within_tolerance(self):
        _, findings = audit(mrows=[mrow(miles="648")])
        self.assertNotIn("miles-odometer-mismatch",
                         codes(findings))

    def test_duplicate_mileage_row(self):
        summary, findings = audit(
            mrows=[mrow(), mrow()])
        self.assertIn("duplicate-mileage-row",
                      codes(findings))
        self.assertEqual(summary["total_miles"], 650)

    def test_odometer_gap(self):
        _, findings = audit(mrows=[
            mrow(),
            mrow(date="2026-10-06", jurisdiction="OK",
                 miles="520", odo_start="100700",
                 odo_end="101220")],
            frows=[frow(gallons="180", total="630")])
        self.assertIn("odometer-gap", codes(findings))

    def test_odometer_gap_exactly_at_limit_passes(self):
        _, findings = audit(mrows=[
            mrow(),
            mrow(date="2026-10-06", jurisdiction="OK",
                 miles="520", odo_start="100660",
                 odo_end="101180")],
            frows=[frow(gallons="180", total="630")])
        self.assertNotIn("odometer-gap", codes(findings))

    def test_odometer_gap_custom_limit(self):
        _, findings = audit(mrows=[
            mrow(),
            mrow(date="2026-10-06", jurisdiction="OK",
                 miles="520", odo_start="100700",
                 odo_end="101220")],
            frows=[frow(gallons="180", total="630")],
            gap_miles=100)
        self.assertNotIn("odometer-gap", codes(findings))

    def test_odometer_overlap(self):
        _, findings = audit(mrows=[
            mrow(),
            mrow(date="2026-10-06", jurisdiction="OK",
                 miles="520", odo_start="100600",
                 odo_end="101120")],
            frows=[frow(gallons="180", total="630")])
        self.assertIn("odometer-overlap", codes(findings))

    def test_same_day_multiple_jurisdictions_ok(self):
        summary, findings = audit(mrows=[
            mrow(miles="300", odo_end="100300"),
            mrow(jurisdiction="OK", miles="350",
                 odo_start="100300", odo_end="100650")])
        self.assertEqual(findings, [])
        self.assertEqual(summary["jurisdictions"], 2)

    def test_missing_odometer_columns_warns_once(self):
        mtext = ("date,unit,jurisdiction,miles\n"
                 "2026-10-05,101,TX,650\n"
                 "2026-10-06,101,OK,520\n")
        ftext = F_HEADER + "\n" + frow(
            gallons="180", total="630") + "\n"
        _, findings = doctor.audit_texts(
            mtext, ftext, doctor.default_opts())
        self.assertEqual(codes(findings).count(
            "missing-column"), 1)


class TestFuelChecks(unittest.TestCase):
    def test_missing_gallons(self):
        _, findings = audit(frows=[frow(gallons="",
                                        total="")])
        self.assertIn("missing-gallons", codes(findings))

    def test_invalid_gallons(self):
        _, findings = audit(frows=[frow(gallons="many")])
        self.assertIn("invalid-gallons", codes(findings))

    def test_negative_gallons(self):
        _, findings = audit(frows=[frow(gallons="-5")])
        self.assertIn("negative-gallons", codes(findings))

    def test_zero_gallons_warns(self):
        _, findings = audit(frows=[
            frow(gallons="0", total="0"),
            frow(date="2026-10-06", vendor="Loves")])
        self.assertIn("zero-gallons", codes(findings))

    def test_missing_receipt_fields_listed(self):
        _, findings = audit(frows=[
            frow(location="", purchaser="")])
        hits = [f for f in findings
                if f.code == "missing-receipt-field"]
        self.assertEqual(len(hits), 1)
        self.assertIn("seller address", hits[0].message)
        self.assertIn("purchaser", hits[0].message)

    def test_missing_price_is_receipt_field(self):
        _, findings = audit(frows=[
            frow(price="", total="")])
        hits = [f for f in findings
                if f.code == "missing-receipt-field"]
        self.assertIn("price", hits[0].message)

    def test_total_alone_satisfies_price(self):
        _, findings = audit(frows=[frow(price="")])
        self.assertNotIn("missing-receipt-field",
                         codes(findings))

    def test_missing_vendor_column_warns_once(self):
        ftext = ("date,unit,jurisdiction,gallons,"
                 "fuel_type,price_per_gallon,"
                 "vendor_location,purchaser\n"
                 "2026-10-05,101,TX,100,diesel,3.50,"
                 "Dallas TX,Amir\n"
                 "2026-10-06,101,TX,50,diesel,3.50,"
                 "Dallas TX,Amir\n")
        mtext = M_HEADER + "\n" + mrow(
            miles="975", odo_end="100975") + "\n"
        _, findings = doctor.audit_texts(
            mtext, ftext, doctor.default_opts())
        self.assertEqual(codes(findings).count(
            "missing-column"), 1)
        self.assertNotIn("missing-receipt-field",
                         codes(findings))

    def test_invalid_price(self):
        _, findings = audit(frows=[frow(price="free")])
        self.assertIn("invalid-price", codes(findings))

    def test_negative_price(self):
        _, findings = audit(frows=[frow(price="-1")])
        self.assertIn("negative-price", codes(findings))

    def test_price_total_mismatch(self):
        _, findings = audit(frows=[frow(total="999")])
        self.assertIn("price-total-mismatch",
                      codes(findings))

    def test_price_total_within_a_dollar(self):
        _, findings = audit(frows=[frow(total="350.99")])
        self.assertNotIn("price-total-mismatch",
                         codes(findings))

    def test_unknown_fuel_type(self):
        _, findings = audit(frows=[
            frow(fuel_type="mystery juice")])
        self.assertIn("unknown-fuel-type",
                      codes(findings))

    def test_gasoline_known(self):
        _, findings = audit(frows=[
            frow(fuel_type="gasoline")])
        self.assertNotIn("unknown-fuel-type",
                         codes(findings))

    def test_reefer_excluded_from_tractor_gallons(self):
        summary, findings = audit(frows=[
            frow(),
            frow(date="2026-10-06", gallons="20",
                 total="70", vendor="TA",
                 fuel_type="reefer diesel",
                 note="reefer tank")])
        self.assertIn("reefer-fuel", codes(findings))
        self.assertEqual(summary["tractor_gallons"], 100)
        self.assertEqual(summary["reefer_gallons"], 20)
        self.assertEqual(summary["fleet_mpg"], 6.5)

    def test_auxiliary_note_marks_reefer(self):
        _, findings = audit(frows=[
            frow(note="auxiliary power unit")])
        self.assertIn("reefer-fuel", codes(findings))

    def test_bulk_fuel_warns(self):
        _, findings = audit(frows=[
            frow(note="bulk tank fill")])
        self.assertIn("bulk-fuel", codes(findings))

    def test_duplicate_fuel_row(self):
        summary, findings = audit(frows=[frow(), frow()])
        self.assertIn("duplicate-fuel-row",
                      codes(findings))
        self.assertEqual(summary["tractor_gallons"], 100)

    def test_duplicate_fuel_different_price_noted(self):
        _, findings = audit(frows=[
            frow(), frow(price="3.99", total="399")])
        hits = [f for f in findings
                if f.code == "duplicate-fuel-row"]
        self.assertIn("price differs", hits[0].message)

    def test_same_fill_different_vendor_not_duplicate(self):
        _, findings = audit(frows=[
            frow(), frow(vendor="Loves")],
            mrows=[mrow(miles="1300",
                        odo_end="101300")])
        self.assertNotIn("duplicate-fuel-row",
                         codes(findings))

    def test_liters_suspected_canada(self):
        _, findings = audit(
            mrows=[mrow(jurisdiction="ON", miles="2600",
                        odo_end="102600")],
            frows=[frow(jurisdiction="ON", gallons="400",
                        price="1.45", total="580")])
        self.assertIn("liters-suspected", codes(findings))

    def test_large_fill_us(self):
        _, findings = audit(
            mrows=[mrow(miles="2600", odo_end="102600")],
            frows=[frow(gallons="400", total="1400")])
        self.assertIn("large-fill", codes(findings))
        self.assertNotIn("liters-suspected",
                         codes(findings))

    def test_fill_exactly_at_limit_passes(self):
        _, findings = audit(
            mrows=[mrow(jurisdiction="ON", miles="1950",
                        odo_end="101950")],
            frows=[frow(jurisdiction="ON", gallons="300",
                        price="1.45", total="435")])
        self.assertNotIn("liters-suspected",
                         codes(findings))


class TestCrossChecks(unittest.TestCase):
    def test_fleet_mpg_too_low(self):
        _, findings = audit(frows=[
            frow(gallons="250", total="875")])
        self.assertIn("fleet-mpg-out-of-band",
                      codes(findings))

    def test_fleet_mpg_too_high(self):
        _, findings = audit(frows=[
            frow(gallons="40", total="140")])
        self.assertIn("fleet-mpg-out-of-band",
                      codes(findings))

    def test_fleet_mpg_exactly_min_passes(self):
        _, findings = audit(
            mrows=[mrow(miles="400", odo_end="100400")])
        self.assertNotIn("fleet-mpg-out-of-band",
                         codes(findings))

    def test_fleet_mpg_exactly_max_passes(self):
        _, findings = audit(
            mrows=[mrow(miles="1200", odo_end="101200")])
        self.assertNotIn("fleet-mpg-out-of-band",
                         codes(findings))

    def test_custom_mpg_band(self):
        _, findings = audit(min_mpg=7.0, max_mpg=9.0)
        self.assertIn("fleet-mpg-out-of-band",
                      codes(findings))

    def test_unit_mpg_out_of_band_warns(self):
        _, findings = audit(
            mrows=[mrow(),
                   mrow(unit="102", miles="200",
                        odo_start="200000",
                        odo_end="200200")],
            frows=[frow(),
                   frow(unit="102", vendor="Loves")])
        self.assertIn("unit-mpg-out-of-band",
                      codes(findings))

    def test_unit_mpg_outlier(self):
        mrows = []
        frows = []
        for index, unit in enumerate(
                ("201", "202", "203")):
            base = 100000 * (index + 1)
            mrows.append(mrow(
                unit=unit, miles="1300",
                odo_start=str(base),
                odo_end=str(base + 1300)))
        frows = [frow(unit="201", gallons="200",
                      total="700"),
                 frow(unit="202", gallons="200",
                      total="700", vendor="Loves"),
                 frow(unit="203", gallons="130",
                      total="455", vendor="TA")]
        _, findings = audit(mrows=mrows, frows=frows)
        hits = [f for f in findings
                if f.code == "unit-mpg-outlier"]
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0].unit, "203")

    def test_outlier_needs_three_units(self):
        _, findings = audit(
            mrows=[mrow(),
                   mrow(unit="102", miles="1300",
                        odo_start="200000",
                        odo_end="201300")],
            frows=[frow(),
                   frow(unit="102", vendor="Loves")])
        self.assertNotIn("unit-mpg-outlier",
                         codes(findings))

    def test_miles_no_fuel(self):
        _, findings = audit(mrows=[
            mrow(),
            mrow(unit="103", jurisdiction="KS",
                 miles="900", odo_start="300000",
                 odo_end="300900")])
        hits = [f for f in findings
                if f.code == "miles-no-fuel"]
        self.assertEqual([h.unit for h in hits], ["103"])

    def test_fuel_no_miles(self):
        _, findings = audit(frows=[
            frow(),
            frow(unit="104", vendor="Loves")])
        self.assertIn("fuel-no-miles", codes(findings))

    def test_reefer_only_unit_no_fuel_no_miles(self):
        _, findings = audit(frows=[
            frow(),
            frow(unit="108", gallons="40", total="140",
                 vendor="TA",
                 fuel_type="reefer diesel")])
        self.assertNotIn("fuel-no-miles", codes(findings))

    def test_fuel_jurisdiction_not_driven_is_note(self):
        summary, findings = audit(frows=[
            frow(),
            frow(jurisdiction="OK", gallons="10",
                 total="35", vendor="Loves")],
            mrows=[mrow(miles="715", odo_end="100715")])
        hits = [f for f in findings
                if f.code ==
                "fuel-jurisdiction-not-driven"]
        self.assertEqual(len(hits), 1)
        self.assertEqual(hits[0].severity, "note")
        self.assertEqual(summary["notes"], 1)
        self.assertEqual(summary["errors"], 0)

    def test_miles_jurisdiction_no_fuel_is_fine(self):
        _, findings = audit(mrows=[
            mrow(miles="300", odo_end="100300"),
            mrow(jurisdiction="KS", miles="350",
                 odo_start="100300", odo_end="100650")])
        self.assertEqual(findings, [])

    def test_outside_quarter_excluded(self):
        summary, findings = audit(
            mrows=[mrow(),
                   mrow(date="2026-09-30", unit="104",
                        miles="400", odo_start="400000",
                        odo_end="400400")],
            **q4())
        self.assertIn("outside-quarter", codes(findings))
        self.assertEqual(summary["total_miles"], 650)

    def test_quarter_first_and_last_day_included(self):
        summary, findings = audit(
            mrows=[mrow(date="2026-10-01",
                        miles="300", odo_end="100300"),
                   mrow(date="2026-12-31",
                        jurisdiction="OK", miles="350",
                        odo_start="100300",
                        odo_end="100650")],
            frows=[frow(date="2026-12-31")],
            **q4())
        self.assertNotIn("outside-quarter",
                         codes(findings))
        self.assertEqual(summary["total_miles"], 650)

    def test_multiple_quarters_without_flag(self):
        _, findings = audit(mrows=[
            mrow(),
            mrow(date="2026-09-30", jurisdiction="OK",
                 miles="350", odo_start="100650",
                 odo_end="101000")],
            frows=[frow(gallons="154", total="539")])
        self.assertIn("multiple-quarters",
                      codes(findings))

    def test_deadhead_loaded_equals_total(self):
        _, findings = audit(mrows=[mrow(loaded="650")])
        self.assertIn("deadhead-possibly-omitted",
                      codes(findings))

    def test_deadhead_present_no_warning(self):
        _, findings = audit(mrows=[
            mrow(loaded="600", deadhead="50")])
        self.assertNotIn("deadhead-possibly-omitted",
                         codes(findings))

    def test_deadhead_miles_type_all_loaded(self):
        _, findings = audit(mrows=[
            mrow(miles="300", odo_end="100300",
                 mtype="loaded"),
            mrow(jurisdiction="OK", miles="350",
                 odo_start="100300", odo_end="100650",
                 mtype="loaded")])
        self.assertIn("deadhead-possibly-omitted",
                      codes(findings))

    def test_deadhead_mixed_types_no_warning(self):
        _, findings = audit(mrows=[
            mrow(miles="300", odo_end="100300",
                 mtype="loaded"),
            mrow(jurisdiction="OK", miles="350",
                 odo_start="100300", odo_end="100650",
                 mtype="deadhead")])
        self.assertNotIn("deadhead-possibly-omitted",
                         codes(findings))

    def test_per_jurisdiction_summary(self):
        summary, _ = audit(mrows=[
            mrow(miles="300", odo_end="100300"),
            mrow(jurisdiction="OK", miles="350",
                 odo_start="100300", odo_end="100650")],
            frows=[frow(gallons="60", total="210"),
                   frow(jurisdiction="OK", gallons="40",
                        total="140", vendor="Loves")])
        table = {e["jurisdiction"]: e
                 for e in summary["per_jurisdiction"]}
        self.assertEqual(table["TX"]["miles"], 300)
        self.assertEqual(table["OK"]["gallons"], 40)
        self.assertAlmostEqual(
            table["TX"]["miles_share_pct"], 46.2)

    def test_health_score_formula(self):
        summary, _ = audit(frows=[frow(), frow()])
        # 1 error over 3 rows: 100 - 100 // 3 = 67.
        self.assertEqual(summary["errors"], 1)
        self.assertEqual(summary["health_score"], 67)

    def test_notes_do_not_hurt_health(self):
        summary, _ = audit(frows=[
            frow(),
            frow(jurisdiction="OK", gallons="10",
                 total="35", vendor="Loves")],
            mrows=[mrow(miles="715", odo_end="100715")])
        self.assertEqual(summary["health_score"], 100)


class TestSamples(unittest.TestCase):
    def run_sample(self, mileage, fuel, *extra):
        out = io.StringIO()
        with redirect_stdout(out):
            code = doctor.main([
                os.path.join(SAMPLES, mileage),
                os.path.join(SAMPLES, fuel),
                "--quarter", "2026Q4"] + list(extra))
        return code, out.getvalue()

    def test_findings_csv_includes_every_example_in_report_order(self):
        baseline = self.run_sample("mileage.csv", "fuel.csv",
                                   "--max-examples", "0")
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "findings.csv")
            result = self.run_sample("mileage.csv", "fuel.csv",
                                     "--max-examples", "0",
                                     "--findings-out", path)
            self.assertEqual(result, baseline)
            with open(path, newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))
        self.assertEqual([r["severity"] for r in rows],
                         ["error"] * 18 + ["warning"] * 11 + ["note"])
        _, verbose = self.run_sample("mileage.csv", "fuel.csv",
                                     "--verbose")
        details = verbose.split("\nFindings:\n")[1].splitlines()
        self.assertEqual(["  %(subject)s: %(message)s" % r for r in rows],
                         [s for s in details if s.startswith("  ")])

    def test_clean_findings_csv_has_only_header(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "findings.csv")
            code, report = self.run_sample(
                "clean-mileage.csv", "clean-fuel.csv",
                "--json", "--findings-out", path)
            self.assertEqual(code, 0)
            self.assertEqual(json.loads(report)["findings"], [])
            with open(path, newline="", encoding="utf-8") as handle:
                self.assertEqual(list(csv.reader(handle)), [
                    ["severity", "code", "source", "subject", "message"]])

    def test_findings_csv_cannot_replace_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = os.path.join(tmp, "report.csv")
            with redirect_stderr(io.StringIO()):
                code, _ = self.run_sample(
                    "mileage.csv", "fuel.csv", "--out", path,
                    "--findings-out", path)
            self.assertEqual(code, 2)
            self.assertFalse(os.path.exists(path))

    def test_messy_sample(self):
        code, text = self.run_sample("mileage.csv",
                                     "fuel.csv")
        self.assertEqual(code, 1)
        self.assertIn("Errors: 18  Warnings: 11  "
                      "Notes: 1", text)
        self.assertIn("Health score: 16/100", text)
        self.assertIn("Fleet MPG: 3.22", text)

    def test_clean_sample(self):
        code, text = self.run_sample("clean-mileage.csv",
                                     "clean-fuel.csv")
        self.assertEqual(code, 0)
        self.assertIn("Errors: 0  Warnings: 0  Notes: 0",
                      text)
        self.assertIn("Health score: 100/100", text)

    def test_messy_sample_names_riskiest_unit(self):
        _, text = self.run_sample("mileage.csv",
                                  "fuel.csv")
        self.assertIn("Riskiest unit: 102 (score 36, HIGH)",
                      text)

    def test_clean_sample_omits_riskiest_unit(self):
        _, text = self.run_sample("clean-mileage.csv",
                                  "clean-fuel.csv")
        self.assertNotIn("Riskiest unit:", text)

    def test_clean_sample_strict(self):
        code, _ = self.run_sample("clean-mileage.csv",
                                  "clean-fuel.csv",
                                  "--strict")
        self.assertEqual(code, 0)

    def test_warnings_only_sample(self):
        code, text = self.run_sample(
            "warnings-only-mileage.csv",
            "warnings-only-fuel.csv")
        self.assertEqual(code, 0)
        self.assertIn("Errors: 0  Warnings: 4  Notes: 0",
                      text)
        self.assertIn("Health score: 95/100", text)

    def test_warnings_only_strict_fails(self):
        code, _ = self.run_sample(
            "warnings-only-mileage.csv",
            "warnings-only-fuel.csv", "--strict")
        self.assertEqual(code, 1)

    def test_messy_fail_on_never(self):
        code, _ = self.run_sample("mileage.csv",
                                  "fuel.csv",
                                  "--fail-on", "never")
        self.assertEqual(code, 0)


class TestCli(unittest.TestCase):
    def test_findings_csv_cannot_overwrite_input(self):
        with tempfile.TemporaryDirectory() as tmp:
            mpath, fpath = self.write_pair(tmp)
            with open(mpath, "rb") as handle:
                original = handle.read()
            with redirect_stderr(io.StringIO()):
                code = doctor.main([mpath, fpath, "--findings-out", mpath])
            self.assertEqual(code, 2)
            with open(mpath, "rb") as handle:
                self.assertEqual(handle.read(), original)

    def write_pair(self, directory):
        mpath = os.path.join(directory, "m.csv")
        fpath = os.path.join(directory, "f.csv")
        with open(mpath, "w") as handle:
            handle.write(M_HEADER + "\n" + mrow() + "\n")
        with open(fpath, "w") as handle:
            handle.write(F_HEADER + "\n" + frow() + "\n")
        return mpath, fpath

    def test_json_output(self):
        with tempfile.TemporaryDirectory() as tmp:
            mpath, fpath = self.write_pair(tmp)
            out = io.StringIO()
            with redirect_stdout(out):
                code = doctor.main([mpath, fpath,
                                    "--json"])
            report = json.loads(out.getvalue())
            self.assertEqual(code, 0)
            self.assertEqual(report["tool"],
                             "ifta-fuel-doctor")
            self.assertEqual(
                report["summary"]["fleet_mpg"], 6.5)
            self.assertEqual(report["findings"], [])

    def test_out_file(self):
        with tempfile.TemporaryDirectory() as tmp:
            mpath, fpath = self.write_pair(tmp)
            out_path = os.path.join(tmp, "report.txt")
            code = doctor.main([mpath, fpath,
                                "--out", out_path])
            self.assertEqual(code, 0)
            with open(out_path) as handle:
                self.assertIn("ifta-fuel-doctor",
                              handle.read())

    def test_missing_file_exit_2(self):
        err = io.StringIO()
        with redirect_stderr(err):
            code = doctor.main(["/nope/m.csv",
                                "/nope/f.csv"])
        self.assertEqual(code, 2)

    def test_bad_quarter_exit_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            mpath, fpath = self.write_pair(tmp)
            err = io.StringIO()
            with redirect_stderr(err):
                code = doctor.main([mpath, fpath,
                                    "--quarter", "Q4"])
            self.assertEqual(code, 2)

    def test_min_over_max_exit_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            mpath, fpath = self.write_pair(tmp)
            err = io.StringIO()
            with redirect_stderr(err):
                code = doctor.main([mpath, fpath,
                                    "--min-mpg", "12",
                                    "--max-mpg", "4"])
            self.assertEqual(code, 2)

    def test_negative_threshold_exit_2(self):
        with tempfile.TemporaryDirectory() as tmp:
            mpath, fpath = self.write_pair(tmp)
            err = io.StringIO()
            with redirect_stderr(err):
                code = doctor.main([mpath, fpath,
                                    "--gap-miles", "-1"])
            self.assertEqual(code, 2)

    def test_both_stdin_exit_2(self):
        err = io.StringIO()
        with redirect_stderr(err):
            code = doctor.main(["-", "-"])
        self.assertEqual(code, 2)

    def test_check_flag(self):
        code, _ = TestSamples().run_sample(
            "mileage.csv", "fuel.csv", "--check")
        self.assertEqual(code, 1)

    def test_fail_on_warning(self):
        code, _ = TestSamples().run_sample(
            "warnings-only-mileage.csv",
            "warnings-only-fuel.csv",
            "--fail-on", "warning")
        self.assertEqual(code, 1)

    def test_verbose_shows_all(self):
        code, text = TestSamples().run_sample(
            "mileage.csv", "fuel.csv", "--verbose",
            "--max-examples", "1")
        self.assertNotIn("and %d more" % 3, text)
        self.assertIn("unit 111", text)

    def test_max_examples_caps(self):
        code, text = TestSamples().run_sample(
            "mileage.csv", "fuel.csv",
            "--max-examples", "1")
        self.assertIn("... and 3 more (use --verbose)",
                      text)


if __name__ == "__main__":
    unittest.main()
