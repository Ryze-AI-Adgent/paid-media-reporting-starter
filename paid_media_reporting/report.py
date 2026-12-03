"""Build delivery and attribution totals in SQLite, then render the report."""

import csv
import io
import json
import sqlite3
from collections import defaultdict
from contextlib import closing
from datetime import timedelta
from html import escape
from pathlib import Path
from tempfile import TemporaryDirectory

from .inputs import load_config


SQL_DIR = Path(__file__).with_name("sql")
MICRO = 1_000_000
SCHEMA = """
CREATE TABLE campaign_day (
    week_start TEXT NOT NULL, platform TEXT NOT NULL, account_id TEXT NOT NULL,
    campaign_id TEXT NOT NULL, campaign_name TEXT NOT NULL,
    impressions INTEGER NOT NULL, clicks INTEGER NOT NULL, spend INTEGER NOT NULL,
    conversions INTEGER NOT NULL, conversion_value INTEGER,
    conversion_event TEXT NOT NULL, click_window_days INTEGER NOT NULL,
    view_window_days INTEGER NOT NULL, attribution_model TEXT NOT NULL,
    conversion_date_basis TEXT NOT NULL
)
"""
ATTRIBUTION_FIELDS = (
    "platform", "conversion_event", "click_window_days", "view_window_days",
    "attribution_model", "conversion_date_basis",
)


def monday(day):
    return day - timedelta(days=day.weekday())


def days_in(week):
    return [week + timedelta(days=offset) for offset in range(7)]


def totals(rows, currency, rates):
    latest = {}
    for row in sorted(rows, key=lambda row: row.date):
        latest[row.key[:3]] = row.campaign_name

    staged = []
    for row in rows:
        rate = 1 if row.currency == currency else rates.get((row.date, row.currency))
        if rate is None:
            raise ValueError(f"missing FX rate for {row.date} {row.currency} -> {currency}")
        value = row.conversion_value
        staged.append((
            monday(row.date).isoformat(), row.platform, row.account_id, row.campaign_id,
            latest[row.key[:3]], row.impressions, row.clicks,
            round(row.spend * rate * MICRO), round(row.conversions * MICRO),
            round(value * rate * MICRO) if value is not None else None,
            row.conversion_event, row.click_window_days, row.view_window_days,
            row.attribution_model, row.conversion_date_basis,
        ))

    with closing(sqlite3.connect(":memory:")) as connection:
        connection.row_factory = sqlite3.Row
        connection.execute(SCHEMA)
        connection.executemany("INSERT INTO campaign_day VALUES (" + ", ".join(["?"] * 15) + ")", staged)
        return [
            [dict(row) for row in connection.execute((SQL_DIR / query).read_text(encoding="utf-8"))]
            for query in ("weekly_delivery.sql", "weekly_attribution.sql")
        ]


def coverage(rows, week, previous):
    observed = defaultdict(set)
    for row in rows:
        observed[row.platform, row.account_id].add(row.date)
    return [
        {
            "platform": platform,
            "account_id": account,
            "missing_current_days": [str(day) for day in days_in(week) if day not in dates],
            "missing_prior_days": [str(day) for day in days_in(previous) if day not in dates],
        }
        for (platform, account), dates in sorted(observed.items())
    ]


def md_cell(value):
    return escape(str(value), quote=False).replace("\\", "&#92;").replace("|", "&#124;").replace(
        "`", "&#96;"
    ).replace("[", "&#91;").replace("]", "&#93;").replace("*", "&#42;").replace("_", "&#95;")


def formatted(value, suffix="", precision=2):
    return "—" if value is None else f"{value:,.{precision}f}{suffix}"


def count(value):
    return f"{value:,.6f}".rstrip("0").rstrip(".")


def change(current, previous):
    return "—" if not previous or current is None else f"{(current - previous) / previous:+.1%}"


def table(headers, rows):
    def line(values):
        return "| " + " | ".join(str(value) for value in values) + " |"

    return [line(headers), line(["---"] * len(headers)), *(line(row) for row in rows)]


def render(week, previous, currency, delivery, attribution, quality):
    current_week = str(week)
    lines = [
        "# Weekly paid media report", "",
        f"**{week} to {days_in(week)[-1]}** · Compared with {previous} to "
        f"{days_in(previous)[-1]} · {currency}", "",
        "## Delivery", "",
    ]
    current_delivery = {row["platform"]: row for row in delivery if row["week_start"] == current_week}
    prior_delivery = {row["platform"]: row for row in delivery if row["week_start"] != current_week}
    delivery_results = []
    for platform in sorted(current_delivery.keys() | prior_delivery.keys()):
        row = current_delivery.get(platform, {})
        spend = row.get("spend")
        prior_spend = prior_delivery.get(platform, {}).get("spend")
        delivery_results.append((
            platform or "**Total**", formatted(spend), formatted(prior_spend),
            change(spend, prior_spend), formatted(row.get("impressions"), precision=0),
            formatted(row.get("clicks"), precision=0),
        ))
    lines.extend(table(
        ("Platform", f"Spend ({currency})", "Prior spend", "Spend WoW", "Impressions", "Clicks"),
        delivery_results,
    ))
    lines += ["", "## Platform-attributed results", ""]
    platform_rows = [row for row in attribution if row["scope"] == "platform"]
    historical = {
        tuple(row[field] for field in ATTRIBUTION_FIELDS): row
        for row in platform_rows if row["week_start"] != current_week
    }
    results = []
    current_groups = set()
    for row in platform_rows:
        if row["week_start"] != current_week:
            continue
        key = tuple(row[field] for field in ATTRIBUTION_FIELDS)
        current_groups.add(key)
        platform, event, click_days, view_days, model, basis = key
        prior = historical.get(key, {})
        results.append((
            platform, md_cell(event),
            f"{click_days}d click / {view_days}d view · {md_cell(model)} · {basis} date",
            count(row["conversions"]), change(row["conversions"], prior.get("conversions")),
            formatted(row["cpa"]), change(row["cpa"], prior.get("cpa")),
            formatted(row["roas"], "x"), change(row["roas"], prior.get("roas")),
        ))
    lines.extend(table(
        ("Platform", "Event", "Attribution", "Conv.", "Conv. WoW", f"CPA ({currency})",
         "CPA WoW", "ROAS", "ROAS WoW"), results,
    ))
    lines += [
        "", "Use the attribution CSV for spend, conversion value, and campaign detail. "
        "Compare conversion metrics within the same platform, event, and attribution settings.",
    ]
    prior_only_groups = historical.keys() - current_groups
    if prior_only_groups:
        lines += ["", f"Prior-week attribution groups with no current rows: {len(prior_only_groups)}."]
    lines += [
        "", "## Data quality", "",
        f"- Campaign-day rows in the two report weeks: {quality['report_rows']}.",
        f"- Identical rows removed across all inputs: {quality['duplicate_rows']}.",
        f"- Report rows with unknown conversion value: {quality['missing_value_rows']}.",
    ]
    incomplete = [
        item for item in quality["coverage"]
        if item["missing_current_days"] or item["missing_prior_days"]
    ]
    if incomplete:
        lines += ["- Some accounts have days without rows. Interpret week-over-week changes with coverage in view."]
        for item in incomplete:
            lines.append(
                f"  - {item['platform']} / {md_cell(item['account_id'])}: "
                f"{len(item['missing_current_days'])} current and {len(item['missing_prior_days'])} prior days missing."
            )
    else:
        lines.append("- Each included account has rows on all 14 dates.")
    lines += [
        "", "A dash marks an unavailable result, including a change against a zero or missing baseline. "
        "Platform-attributed conversions can overlap across channels.", "",
    ]
    return "\n".join(lines)


def csv_output(rows, currency):
    stream = io.StringIO(newline="")
    columns = ["reporting_currency", *rows[0]]
    writer = csv.DictWriter(stream, fieldnames=columns, lineterminator="\n")
    writer.writeheader()
    formula_prefixes = ("=", "+", "-", "@", "＝", "＋", "－", "＠")
    for row in rows:
        safe = {
            key: "'" + value if isinstance(value, str) and value.startswith(formula_prefixes) else value
            for key, value in row.items()
        }
        writer.writerow({"reporting_currency": currency, **safe})
    return stream.getvalue()


def build_report(config, week=None):
    currency, records, duplicates, rates = load_config(config)
    if not records:
        raise ValueError("the inputs contain no campaign rows")
    if week is None:
        week = monday(max(row.date for row in records))
    if week.weekday() != 0:
        raise ValueError("--week must be a Monday")
    previous = week - timedelta(days=7)
    end = days_in(week)[-1]
    if not any(week <= row.date <= end for row in records):
        raise ValueError(f"no campaign rows for the week of {week}")
    rows = [row for row in records if previous <= row.date <= end]
    delivery, attribution = totals(rows, currency, rates)
    quality = {
        "week_start": str(week),
        "prior_week_start": str(previous),
        "reporting_currency": currency,
        "input_rows": len(records) + duplicates,
        "duplicate_rows": duplicates,
        "report_rows": len(rows),
        "missing_value_rows": sum(row.conversion_value is None for row in rows),
        "source_currencies": sorted({row.currency for row in rows}),
        "coverage": coverage(rows, week, previous),
    }
    return {
        "weekly-report.md": render(week, previous, currency, delivery, attribution, quality),
        "weekly-delivery.csv": csv_output(delivery, currency),
        "weekly-attribution.csv": csv_output(attribution, currency),
        "data-quality.json": json.dumps(quality, indent=2, ensure_ascii=False) + "\n",
    }


def write_report(destination, documents):
    if destination.exists():
        raise ValueError(f"output path already exists: {destination}. Choose a new directory.")
    destination.parent.mkdir(parents=True, exist_ok=True)
    with TemporaryDirectory(prefix=".paid-media-", dir=destination.parent) as temp:
        staged = Path(temp) / "report"
        staged.mkdir()
        for name, content in documents.items():
            (staged / name).write_text(content, encoding="utf-8", newline="\n")
        staged.rename(destination)
