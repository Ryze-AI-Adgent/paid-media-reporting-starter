"""Command-line entry point."""

import argparse
import csv
import sqlite3
from pathlib import Path

from . import __version__
from .inputs import parse_date
from .report import build_report, write_report


DEFAULT_SAMPLE = Path(__file__).resolve().parents[1] / "sample" / "report.json"


def main(argv=None):
    parser = argparse.ArgumentParser(
        prog="python -m paid_media_reporting",
        description="Build a weekly paid media report from local CSV exports.",
    )
    parser.add_argument("--config", type=Path, default=DEFAULT_SAMPLE, help="input manifest (default: sample)")
    parser.add_argument("--week", metavar="YYYY-MM-DD", help="Monday of the reporting week (default: latest)")
    parser.add_argument("--output", type=Path, default=Path("output/weekly-report"),
                        help="new report directory (default: output/weekly-report)")
    parser.add_argument("--version", action="version", version=__version__)
    args = parser.parse_args(argv)
    try:
        week = parse_date(args.week) if args.week is not None else None
        write_report(args.output, build_report(args.config, week))
    except (ValueError, KeyError, TypeError, OSError, OverflowError, csv.Error, sqlite3.Error) as exc:
        parser.exit(2, f"Report error: {exc}\n")
    print(f"Wrote weekly paid media report to {args.output}")


if __name__ == "__main__":
    main()
