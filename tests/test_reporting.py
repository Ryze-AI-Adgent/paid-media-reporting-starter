import csv
import io
import json
import subprocess
import sys
import unittest
from datetime import date
from pathlib import Path
from tempfile import TemporaryDirectory

from paid_media_reporting.inputs import FIELDS
from paid_media_reporting.report import build_report


ROOT = Path(__file__).resolve().parents[1]
SAMPLE = ROOT / "sample" / "report.json"
CURRENT = "2026-11-09"
PRIOR = "2026-11-02"
BASE = {
    "date": CURRENT, "account_id": "001", "campaign_id": "007", "campaign_name": "Campaign",
    "currency": "USD", "impressions": "100", "clicks": "12", "spend": "25",
    "conversions": "2", "conversion_value": "100", "conversion_event": "Purchase",
    "click_window_days": "7", "view_window_days": "0", "attribution_model": "Standard",
    "conversion_date_basis": "interaction",
}


def rows(documents, name, **criteria):
    reader = csv.DictReader(io.StringIO(documents[name]))
    return [row for row in reader if all(row[key] == value for key, value in criteria.items())]


class FixtureCase(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory(prefix=".report-test-", dir=ROOT)
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.manifest = self.root / "report.json"
        self.config = {"reporting_currency": "USD", "sources": []}

    def add_source(self, records, name="source.csv", platform="Meta Ads"):
        with (self.root / name).open("w", encoding="utf-8-sig", newline="") as stream:
            writer = csv.DictWriter(stream, fieldnames=FIELDS)
            writer.writeheader()
            writer.writerows([BASE | record for record in records])
        self.config["sources"].append({
            "path": name,
            "platform": platform,
            "columns": {field: field for field in FIELDS},
        })

    def add_fx(self, *rates):
        self.config["fx_rates"] = "fx.csv"
        with (self.root / "fx.csv").open("w", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(("date", "currency", "reporting_currency", "rate"))
            writer.writerows(rates)

    def run_report(self, week=None):
        self.manifest.write_text(json.dumps(self.config), encoding="utf-8")
        return build_report(self.manifest, week)

    def test_exact_duplicates_across_files_count_once(self):
        self.add_source([{}])
        self.add_source([{"spend": "25.000"}], "overlap.csv")
        documents = self.run_report()
        quality = json.loads(documents["data-quality.json"])
        self.assertEqual((quality["input_rows"], quality["duplicate_rows"], quality["report_rows"]), (2, 1, 1))
        total, = rows(documents, "weekly-delivery.csv", scope="total")
        self.assertEqual(float(total["spend"]), 25)

    def test_conflicting_duplicates_report_both_locations(self):
        self.add_source([{}])
        self.add_source([{"spend": "26"}], "overlap.csv")
        with self.assertRaisesRegex(ValueError, r"overlap\.csv:2: conflicting .*source\.csv:2"):
            self.run_report()

    def test_overlapping_attribution_exports_do_not_double_spend(self):
        self.add_source([{}, {"click_window_days": "1"}])
        with self.assertRaisesRegex(ValueError, "conflicting campaign-day duplicate"):
            self.run_report()

    def test_same_id_on_different_accounts_or_platforms_is_valid(self):
        self.add_source([{}, {"account_id": "002"}])
        self.add_source([{}], "google.csv", "Google Ads")
        documents = self.run_report()
        campaigns = rows(documents, "weekly-attribution.csv", scope="campaign")
        self.assertEqual(
            {(row["platform"], row["account_id"], row["campaign_id"]) for row in campaigns},
            {("Google Ads", "001", "007"), ("Meta Ads", "001", "007"), ("Meta Ads", "002", "007")},
        )
        self.assertFalse(rows(documents, "weekly-attribution.csv", scope="total"))

    def test_currency_conversion_is_daily_for_spend_and_value(self):
        self.add_source([{"currency": "EUR"}, {"date": "2026-11-10", "currency": "EUR"}, {"campaign_id": "002"}])
        self.add_fx((CURRENT, "EUR", "USD", "1.2"), ("2026-11-10", "EUR", "USD", "1.1"))
        row, = rows(self.run_report(), "weekly-attribution.csv", scope="platform")
        self.assertAlmostEqual(float(row["spend"]), 82.5)
        self.assertAlmostEqual(float(row["conversion_value"]), 330)
        self.assertAlmostEqual(float(row["cpa"]), 13.75)
        self.assertAlmostEqual(float(row["roas"]), 4)

    def test_missing_fx_fails_even_with_a_rate_from_the_prior_day(self):
        self.add_source([{"currency": "EUR"}])
        self.add_fx(("2026-11-08", "EUR", "USD", "1.2"))
        with self.assertRaisesRegex(ValueError, "missing FX rate for 2026-11-09 EUR -> USD"):
            self.run_report()

    def test_fx_rejects_wrong_target(self):
        self.add_source([{}])
        self.add_fx((CURRENT, "EUR", "GBP", "1.2"))
        with self.assertRaisesRegex(ValueError, "FX table must target USD"):
            self.run_report()

    def test_repeated_fx_key_fails(self):
        self.add_source([{}])
        rate = (CURRENT, "EUR", "USD", "1.2")
        self.add_fx(rate, rate)
        with self.assertRaisesRegex(ValueError, "duplicate FX date and currency"):
            self.run_report()

    def test_attribution_dimensions_are_all_grouped_separately(self):
        self.add_source([
            {}, {"campaign_id": "1", "click_window_days": "1"},
            {"campaign_id": "2", "view_window_days": "1"},
            {"campaign_id": "3", "attribution_model": "Custom"},
            {"campaign_id": "4", "conversion_event": "Lead"},
            {"campaign_id": "5", "conversion_date_basis": "conversion"},
        ])
        documents = self.run_report()
        groups = rows(documents, "weekly-attribution.csv", scope="platform")
        self.assertEqual(len(groups), 6)
        self.assertTrue(all(float(row["conversions"]) == 2 for row in groups))
        total, = rows(documents, "weekly-delivery.csv", scope="total")
        self.assertEqual(float(total["spend"]), 150)

    def test_changed_attribution_settings_get_no_week_over_week_baseline(self):
        self.add_source([{"date": PRIOR}, {"click_window_days": "1"}])
        markdown = self.run_report()["weekly-report.md"]
        self.assertIn("1d click / 0d view · Standard · interaction date | 2 | — | 12.50 | — | 4.00x | —", markdown)
        self.assertIn("Prior-week attribution groups with no current rows: 1.", markdown)

    def test_platform_missing_this_week_displays_prior_spend_and_missing_current(self):
        self.add_source([{"date": PRIOR}])
        self.add_source([{}], "google.csv", "Google Ads")
        markdown = self.run_report()["weekly-report.md"]
        self.assertIn("| Meta Ads | — | 25.00 | — | — | — |", markdown)
        self.assertIn("Meta Ads / 001: 7 current and 6 prior days missing.", markdown)

    def test_missing_value_suppresses_group_roas_but_keeps_cpa(self):
        self.add_source([{}, {"date": "2026-11-10", "conversion_value": ""}])
        row, = rows(self.run_report(), "weekly-attribution.csv", scope="platform")
        self.assertEqual(row["conversion_value"], "")
        self.assertEqual(row["roas"], "")
        self.assertAlmostEqual(float(row["cpa"]), 12.5)

    def test_zero_value_and_zero_denominators(self):
        self.add_source([{"conversions": "0", "conversion_value": "0"}, {
            "campaign_id": "006", "spend": "0", "conversions": "1", "conversion_value": "0",
        }])
        documents = self.run_report()
        zero_conversions, = rows(documents, "weekly-attribution.csv", campaign_id="007")
        zero_spend, = rows(documents, "weekly-attribution.csv", campaign_id="006")
        self.assertEqual((zero_conversions["cpa"], float(zero_conversions["roas"])), ("", 0))
        self.assertEqual((float(zero_spend["cpa"]), zero_spend["roas"]), (0, ""))

    def test_id_survives_rename_and_formula_like_text_is_escaped(self):
        self.add_source([{"campaign_name": "Old"}, {"date": "2026-11-10", "campaign_name": "=New"}])
        row, = rows(self.run_report(), "weekly-attribution.csv", scope="campaign")
        self.assertEqual((row["campaign_id"], row["campaign_name"], float(row["spend"])), ("007", "'=New", 50))

    def test_week_selection_reports_coverage_and_skips_out_of_window_fx(self):
        self.add_source([{"date": PRIOR}, {}, {"date": "2026-11-16", "currency": "EUR"}])
        documents = self.run_report(date.fromisoformat(CURRENT))
        quality = json.loads(documents["data-quality.json"])
        self.assertEqual(quality["report_rows"], 2)
        coverage, = quality["coverage"]
        self.assertEqual(coverage["missing_current_days"][0], "2026-11-10")
        self.assertEqual(len(coverage["missing_prior_days"]), 6)
        self.assertIn("days without rows", documents["weekly-report.md"])

    def test_empty_current_week_is_an_error(self):
        self.add_source([{}])
        with self.assertRaisesRegex(ValueError, "no campaign rows for the week of 2026-11-16"):
            self.run_report(date(2026, 11, 16))

    def test_bad_number_has_file_line_and_field(self):
        self.add_source([{"spend": "NaN"}])
        with self.assertRaisesRegex(ValueError, r"source.csv:2: spend must be a nonnegative number"):
            self.run_report()

    def test_missing_header_fails_early(self):
        self.add_source([{}])
        self.config["sources"][0]["columns"]["spend"] = "unknown"
        with self.assertRaisesRegex(ValueError, "missing CSV columns: unknown"):
            self.run_report()


class SampleTests(unittest.TestCase):
    def setUp(self):
        self.documents = build_report(SAMPLE)

    def test_example_bundle_matches_the_sample_byte_for_byte(self):
        for name, output in self.documents.items():
            with self.subTest(name=name):
                self.assertEqual((ROOT / "examples" / name).read_bytes(), output.encode("utf-8"))

    def test_sample_totals(self):
        total, = rows(self.documents, "weekly-delivery.csv", scope="total", week_start=CURRENT)
        self.assertEqual((float(total["spend"]), total["impressions"], total["clicks"]), (2897.048, "138810", "3899"))
        self.assertNotIn("conversions", total)
        google, = rows(self.documents, "weekly-attribution.csv", scope="platform",
                       platform="Google Ads", week_start=CURRENT)
        self.assertAlmostEqual(float(google["cpa"]), 1295 / 51.5)
        self.assertAlmostEqual(float(google["roas"]), 5642 / 1295)

    def test_sample_has_two_meta_windows_and_leads_without_value(self):
        meta = rows(self.documents, "weekly-attribution.csv", scope="platform",
                    platform="Meta Ads", week_start=CURRENT)
        self.assertEqual(
            [(row["click_window_days"], row["view_window_days"], float(row["conversions"])) for row in meta],
            [("1", "0", 17), ("7", "1", 41)],
        )
        leads, = rows(self.documents, "weekly-attribution.csv", scope="platform",
                      platform="LinkedIn Ads", week_start=CURRENT)
        self.assertEqual((float(leads["conversions"]), leads["roas"]), (11, ""))

    def invoke(self, *args):
        return subprocess.run(
            [sys.executable, "-B", "-m", "paid_media_reporting", *args],
            cwd=ROOT, capture_output=True, text=True, check=False,
        )

    def test_cli_writes_bundle_and_keeps_existing_files_on_retry(self):
        with TemporaryDirectory(prefix=".report-test-", dir=ROOT) as temp:
            output = Path(temp) / "weekly output"
            first = self.invoke("--output", str(output))
            self.assertEqual(first.returncode, 0, first.stderr)
            second = self.invoke("--output", str(output))
            self.assertEqual(second.returncode, 2, second.stderr)
            self.assertIn("already exists", second.stderr)
            self.assertEqual({path.name for path in output.iterdir()}, set(self.documents))
            self.assertEqual((output / "weekly-report.md").read_bytes(),
                             self.documents["weekly-report.md"].encode("utf-8"))

    def test_cli_rejects_non_monday_and_leaves_no_bundle(self):
        with TemporaryDirectory(prefix=".report-test-", dir=ROOT) as temp:
            output = Path(temp) / "report"
            result = self.invoke("--week", "2026-11-10", "--output", str(output))
            self.assertEqual(result.returncode, 2, result.stderr)
            self.assertIn("--week must be a Monday", result.stderr)
            self.assertFalse(output.exists())

    def test_version(self):
        result = self.invoke("--version")
        self.assertEqual((result.returncode, result.stdout.strip()), (0, "1.0.0"))


if __name__ == "__main__":
    unittest.main()
