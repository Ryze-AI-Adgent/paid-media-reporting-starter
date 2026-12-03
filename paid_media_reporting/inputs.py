"""Map campaign-day CSV exports into a common reporting schema."""

import csv
import json
import re
from dataclasses import dataclass
from datetime import date
from decimal import Decimal
from pathlib import Path


PLATFORMS = ("Google Ads", "Meta Ads", "LinkedIn Ads")
FIELDS = (
    "date", "account_id", "campaign_id", "campaign_name", "currency",
    "impressions", "clicks", "spend", "conversions", "conversion_value",
    "conversion_event", "click_window_days", "view_window_days",
    "attribution_model", "conversion_date_basis",
)


@dataclass(frozen=True)
class CampaignDay:
    platform: str
    date: date
    account_id: str
    campaign_id: str
    campaign_name: str
    currency: str
    impressions: int
    clicks: int
    spend: Decimal
    conversions: Decimal
    conversion_value: Decimal | None
    conversion_event: str
    click_window_days: int
    view_window_days: int
    attribution_model: str
    conversion_date_basis: str

    @property
    def key(self):
        return self.platform, self.account_id, self.campaign_id, self.date


def parse_date(value):
    if not re.fullmatch(r"[0-9]{4}-[0-9]{2}-[0-9]{2}", value):
        raise ValueError(f"expected a YYYY-MM-DD date, got {value!r}")
    return date.fromisoformat(value)


def currency_code(value):
    if not re.fullmatch(r"[A-Z]{3}", value):
        raise ValueError(f"expected a three-letter uppercase currency code, got {value!r}")
    return value


def number(value, field, places=6):
    pattern = r"[0-9]+" + (rf"(?:\.[0-9]{{1,{places}}})?" if places else "")
    if not re.fullmatch(pattern, value) or len(value.split(".")[0]) > 12:
        raise ValueError(
            f"{field} must be a nonnegative number with up to 12 integer digits "
            f"and {places} decimal places, got {value!r}"
        )
    return Decimal(value)


def text_field(value, field):
    if not value or any(ord(char) < 32 or ord(char) == 127 for char in value):
        raise ValueError(f"{field} must be nonempty text without control characters")
    return value


def csv_rows(path, required_headers):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream, strict=True)
        try:
            headers = reader.fieldnames or []
            if len(set(headers)) != len(headers):
                raise ValueError(f"{path}: duplicate CSV column names")
            missing = sorted(set(required_headers) - set(headers))
            if missing:
                raise ValueError(f"{path}: missing CSV columns: {', '.join(missing)}")
            for values in reader:
                location = f"{path}:{reader.line_num}"
                if None in values or None in values.values():
                    raise ValueError(f"{location}: row has a different number of cells than the header")
                yield location, {key: value.strip() for key, value in values.items()}
        except (csv.Error, UnicodeError) as exc:
            raise ValueError(f"{path}:{reader.line_num}: {exc}") from exc


def parse_campaign_day(platform, cells):
    value = cells["conversion_value"]
    basis = cells["conversion_date_basis"]
    if basis not in ("interaction", "conversion"):
        raise ValueError("conversion_date_basis must be interaction or conversion")
    return CampaignDay(
        platform, parse_date(cells["date"]),
        text_field(cells["account_id"], "account_id"),
        text_field(cells["campaign_id"], "campaign_id"),
        text_field(cells["campaign_name"], "campaign_name"),
        currency_code(cells["currency"]),
        int(number(cells["impressions"], "impressions", 0)),
        int(number(cells["clicks"], "clicks", 0)),
        number(cells["spend"], "spend"),
        number(cells["conversions"], "conversions"),
        number(value, "conversion_value") if value else None,
        text_field(cells["conversion_event"], "conversion_event"),
        int(number(cells["click_window_days"], "click_window_days", 0)),
        int(number(cells["view_window_days"], "view_window_days", 0)),
        text_field(cells["attribution_model"], "attribution_model"),
        basis,
    )


def read_exports(root, sources):
    records = {}
    locations = {}
    duplicates = 0
    for source in sources:
        if not isinstance(source, dict) or not isinstance(source.get("path"), str) or not source["path"]:
            raise ValueError("each source needs a CSV path")
        platform = source["platform"]
        if platform not in PLATFORMS:
            raise ValueError(f"unknown source platform {platform!r}")
        path = root / source["path"]
        columns = source.get("columns", {})
        constants = source.get("constants", {})
        if not all(
            isinstance(mapping, dict) and all(isinstance(value, str) for value in mapping.values())
            for mapping in (columns, constants)
        ):
            raise ValueError(f"{path}: columns and constants must be objects with string values")
        if set(columns) & set(constants) or set(columns) | set(constants) != set(FIELDS):
            raise ValueError(f"{path}: map every field exactly once in columns or constants")
        if "date" not in columns:
            raise ValueError(f"{path}: date must be mapped from a CSV column")
        has_rows = False
        for location, values in csv_rows(path, columns.values()):
            has_rows = True
            cells = {field: values[header] for field, header in columns.items()}
            cells.update({key: value.strip() for key, value in constants.items()})
            try:
                row = parse_campaign_day(platform, cells)
            except ValueError as exc:
                raise ValueError(f"{location}: {exc}") from exc
            if row.key in records:
                if row != records[row.key]:
                    previous = locations[row.key]
                    raise ValueError(f"{location}: conflicting campaign-day duplicate of {previous}")
                duplicates += 1
                continue
            records[row.key] = row
            locations[row.key] = location
        if not has_rows:
            raise ValueError(f"{path}: no campaign rows")
    return list(records.values()), duplicates


def read_fx(path, target):
    rates = {}
    for location, cells in csv_rows(path, ("date", "currency", "reporting_currency", "rate")):
        try:
            key = parse_date(cells["date"]), currency_code(cells["currency"])
            rate = number(cells["rate"], "rate", 10)
            if currency_code(cells["reporting_currency"]) != target:
                raise ValueError(f"FX table must target {target}")
            if rate <= 0 or (key[1] == target and rate != 1):
                raise ValueError("FX rate must be positive, and 1 for the reporting currency")
            if key in rates:
                raise ValueError("duplicate FX date and currency")
            rates[key] = rate
        except ValueError as exc:
            raise ValueError(f"{location}: {exc}") from exc
    return rates


def load_config(path: Path):
    config = json.loads(path.read_text(encoding="utf-8-sig"))
    if not isinstance(config, dict):
        raise ValueError("config must be a JSON object")
    target = currency_code(config["reporting_currency"])
    sources = config["sources"]
    if not isinstance(sources, list) or not sources:
        raise ValueError("config sources must be a nonempty list")
    records, duplicates = read_exports(path.parent, sources)
    fx_path = config.get("fx_rates")
    rates = read_fx(path.parent / fx_path, target) if fx_path else {}
    return target, records, duplicates, rates
