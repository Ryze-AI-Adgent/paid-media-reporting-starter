# Paid media export field dictionary

Prepare UTF-8 comma-separated CSVs with one header row. Use daily campaign data with one row per platform, account, campaign, and date. Remove export title lines, footers, totals, and extra breakdowns such as device or placement. Store IDs as text to keep leading zeros. Use a period for decimals and leave out thousands separators and currency symbols.

## Map platform exports

The [sample manifest](../sample/report.json) shows representative cleaned headers. Choose the equivalent columns in your export. Add a separate source entry for each file.

| Platform | Export | Map these metrics |
|---|---|---|
| Google Ads | Campaign report segmented by day | Cost, impressions, clicks, conversions, and conversion value for your selected conversion scope |
| Meta Ads | Campaign-level report with a daily breakdown | Amount spent, impressions, link clicks, selected result count, and its matching value |
| LinkedIn Ads | Campaign performance report with daily rows | Total spent, impressions, clicks, and conversions or Lead Gen Form leads |

Use an aggregate outcome such as `Primary conversions` only when its event mix is consistent across the campaigns and both weeks. If you have parallel attribution reports for the same campaign, choose one set of results per day. Where the platform exports separate click and view columns, use its combined total for the selected window if available. The spend and conversion counts must refer to the same campaign-day scope.

## Manifest

Set `reporting_currency` and add a `sources` list. Each source needs a `platform` from the table above, a CSV `path`, and mappings for every field. `columns` maps each field to its exact CSV header. `constants` supplies string values that apply to every row in that source. Put each field in either `columns` or `constants`. Always map `date` from a CSV header. Relative paths start in the directory that contains the manifest.

| Field | Format and meaning |
|---|---|
| `date` | `YYYY-MM-DD` on the reporting date supplied by the account. Use aligned account time zones for day-level comparisons. |
| `account_id`, `campaign_id` | Stable text identifiers. Uniqueness is scoped to the platform, account, campaign, and date. |
| `campaign_name` | Display label. Campaign export rows use the latest name observed in the two report weeks. |
| `currency` | Three uppercase letters for both spend and conversion value. |
| `impressions`, `clicks` | Nonnegative whole numbers. Keep the click definition consistent within each platform. Cross-platform click totals sum the supplied definitions. |
| `spend` | Nonnegative local-currency amount. Convert micros to currency units before importing. |
| `conversions` | Nonnegative number. Fractional conversions are accepted. Use zero for a confirmed zero. |
| `conversion_value` | Nonnegative local-currency value for the same conversions. Blank means unknown. Zero means known zero. |
| `conversion_event` | One stable label for the chosen outcome, such as `Purchase` or `Lead Form Submit`. |
| `click_window_days`, `view_window_days` | Nonnegative whole days. Zero means the window is excluded. Confirm the settings at the source. |
| `attribution_model` | Label for the actual model used. Use the same label only for matching rules within a platform. |
| `conversion_date_basis` | `interaction` if conversions are assigned to the ad interaction date, or `conversion` if assigned to the conversion date. |

Numeric CSV fields allow up to 12 integer digits. Spend, value, and conversions allow up to six decimal places.

### Daily exchange rates

Set `fx_rates` to a CSV with `date,currency,reporting_currency,rate`. A rate of `1.08` for EUR to USD means 1 EUR = 1.08 USD. Supply one positive rate per source currency and date in the selected weeks, including weekend dates that have campaign rows. Reporting-currency rows always use 1. FX rates support up to ten decimal places. The [sample FX table](../sample/fx-rates.csv) contains fictional rates.

## How to read the report

- Each report covers a Monday-Sunday week and the preceding Monday-Sunday week. Coverage checks count dates with at least one row per account seen in those weeks. Review export completeness separately, especially when an entire campaign or account is absent.
- Spend and conversion value are converted by day, then summed. The loader stores values as whole numbers in millionths. It rounds each FX conversion to the nearest millionth before adding the values. Markdown displays money to two decimal places. CSV includes the underlying ratios.
- CPA is summed spend divided by summed conversions. ROAS is summed conversion value divided by summed spend. A zero denominator leaves the ratio blank. Any unknown conversion value leaves group conversion value and ROAS blank.
- Conversion comparisons use the same platform, event, click window, view window, model, and date basis. A week-over-week change is blank if the prior value is zero or missing. Platform-attributed conversions are useful for reviewing campaigns within a platform. Use first-party order or CRM data to count unique outcomes across platforms.
- Identical overlapping rows count once. For conflicting rows, review the file and row references in the error. Choose the correct snapshot, then rerun the report. Recent conversion counts can change as late events arrive.

The CLI uses in-memory SQLite and writes reports to your chosen local folder. Keep real exports and reports in an ignored folder such as `private/` or `output/`.
