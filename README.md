<!-- ryze-readme-header-v7 -->

<p align="center">
  <a href="https://www.get-ryze.ai/?utm_source=github&amp;utm_medium=readme&amp;utm_campaign=ryze-ai-agent-paid-media-reporting-starter&amp;utm_content=readme_logo">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="assets/ryze-wordmark-dark.png">
      <img alt="Ryze AI" src="assets/ryze-wordmark-light.png" width="270">
    </picture>
  </a>
</p>

<h1 align="center">Ryze AI - Paid Media Reporting Starter for Google, Meta, and LinkedIn Ads</h1>

<p align="center">Build a weekly report from local Google Ads, Meta Ads, and LinkedIn Ads CSVs. Map the CSV fields in JSON and supply FX rates to compare daily spend in one currency. The starter writes delivery, attribution, and data quality reports.</p>

<p align="center"><a href="#workflow-preview">Workflow preview</a> · <a href="#quick-start">Quick start</a> · <a href="#related-ryze-repositories">Related repositories</a> · <a href="#license">License</a></p>

<p align="center">
  <a href="https://www.get-ryze.ai/?utm_source=github&amp;utm_medium=readme&amp;utm_campaign=ryze-ai-agent-paid-media-reporting-starter&amp;utm_content=readme_badge"><img alt="Ryze AI" src="https://img.shields.io/badge/Ryze_AI-FF6B35"></a>
  <a href="LICENSE"><img alt="License: MIT" src="https://img.shields.io/badge/license-MIT-16a34a"></a>
  <a href="https://agentskills.io/"><img alt="Agent Skills" src="https://img.shields.io/badge/Agent_Skills-SKILL.md-6b7280"></a>
</p>

## Workflow preview

<p align="center"><img src="assets/features/skill-and-ryze.gif" width="1280" height="640" alt="Ryze AI - Paid Media Reporting Starter for Google, Meta, and LinkedIn Ads workflow comparison"></p>

| Capability | Without [Ryze](https://www.get-ryze.ai/) | With [Ryze](https://www.get-ryze.ai/) |
| --- | :---: | :---: |
| Build the bundled weekly report from CSV files | ✅ | ✅ |
| Keep account currency and attribution settings next to results | ✅ | ✅ |
| Review missing report coverage | ✅ | ✅ |
| Read authorized ad reports without manually exporting them in a separate live review | ❌ | ✅ |
| Check pacing against weekly targets using current connected spend | ❌ | ✅ |
| Add a current connected GA4 acquisition check alongside the weekly report | ❌ | ✅ |

The starter produces weekly ad reports from CSV files without Ryze. [Connect Ryze](https://help.get-ryze.ai/claude/connect) to save time pulling fresh data from connected ad accounts.

## Overview



<p><a href="#quick-start">Quick start</a> · <a href="examples/weekly-report.md">Sample report</a> · <a href="docs/data-dictionary.md">Field dictionary</a> · <a href="LICENSE">MIT</a></p>

## Quick start

Unpack the repository and run this command from its root with Python 3.11 or later. The starter uses the standard library and SQLite. The sample needs no extra packages, connected accounts, or credentials.

```sh
python -B -m paid_media_reporting
```

Open `output/weekly-report/weekly-report.md`. The fictional sample shows **$2,897.05 in spend, up 14.4% from $2,533.20**. Meta purchase results appear in two attribution groups. The LinkedIn report shows cost per lead. Its ROAS is blank because the export includes no lead value.

| Output | Use it to |
|---|---|
| [weekly-report.md](examples/weekly-report.md) | Read spend and attribution trends for the weekly review |
| [weekly-delivery.csv](examples/weekly-delivery.csv) | Compare spend, impressions, and clicks by platform and week |
| [weekly-attribution.csv](examples/weekly-attribution.csv) | Inspect conversions, conversion value, CPA, and ROAS by platform or campaign |
| [data-quality.json](examples/data-quality.json) | Check removed duplicates, missing account dates, and unknown conversion values |

## Use your own exports

1. Export two weeks of daily campaign data. Keep campaign IDs, account currency, and the conversion settings with the export.
2. Copy [sample/report.json](sample/report.json) into your working folder. Map CSV headers and set any values shared by the whole export. Use the [field dictionary and export guide](docs/data-dictionary.md) to prepare the files.
3. Pick a Monday and a new output directory.

```sh
python -B -m paid_media_reporting --config private/report.json --week 2026-11-09 --output output/2026-11-09
```

Omit `--week` to use the week that contains the most recent date in the exports. For routine reporting, use the most recent complete week. Choose a new output path for each run. If that path already exists, the CLI stops and leaves the earlier report intact. An incompatible schema, conflicting rows, or a missing required FX rate also stops the run.

| Check | What the report does |
|---|---|
| Mixed currencies | Converts spend and conversion value with the supplied daily FX rates |
| Duplicate data | Counts identical campaign-day rows once and stops on conflicting rows |
| Different conversion settings | Groups results by platform, event, attribution windows, model, and date basis |
| Missing data | Flags missing account dates and leaves ratios blank when the inputs are unavailable |

The [delivery SQL](paid_media_reporting/sql/weekly_delivery.sql) and [attribution SQL](paid_media_reporting/sql/weekly_attribution.sql) show how the totals are calculated. Keep platform-attributed conversions separate because multiple platforms can claim the same event.

## Use with Claude Code

Open Claude Code in this directory and run `/paid-media-report` to try the sample. For your own data, pass the manifest path and the Monday that starts the reporting week. The [project skill](.claude/skills/paid-media-report/SKILL.md) runs the CLI, reads its results, and calls out data quality issues before summarizing changes.

## Use data from a connected account

The Python command reads a local JSON manifest and CSV files. For a separate live review, use an authorized connector to request daily results by campaign, account currency, the conversion event, and attribution settings. To use those results in the SQL report, save the required fields to local CSVs and map them in the manifest. Follow the same file format, FX, and attribution rules. See the [Ryze integration guide](https://help.get-ryze.ai/integrations/overview).

All three platforms use the same reporting workflow for field mapping, SQL, and data quality checks. The project skill is a shortcut for running and reviewing the same report.

## Contributing

Run `python -B -m unittest discover -s tests -v`. See [CONTRIBUTING.md](CONTRIBUTING.md) for fixtures and example updates.

## Related [Ryze](https://www.get-ryze.ai/) repositories

- [Ryze AI - Google Ads Claude Skills for Audits, Search Terms, Smart Bidding, Performance Max, and Budget Pacing](https://github.com/Ryze-AI-Adgent/ryze-ai-agent-google-ads-skills): Google Ads Claude skills by [Ryze AI](https://www.get-ryze.ai/) for account audits, search terms, Smart Bidding, and Performance Max.
- [Ryze AI - Conversion Tracking Claude Skills for Google Ads, Meta Ads, and GA4](https://github.com/Ryze-AI-Adgent/ryze-ai-agent-conversion-tracking-skills): Claude skills to audit conversion counts, reconcile order IDs and gate checkout tracking changes from exports.
- [Ryze AI - Google Ads + Meta Ads + GA4 - MCP Server](https://github.com/Ryze-AI-Adgent/ryze-google-ads-meta-ads-ga4-mcp-client-guides): Setup guides, example prompts, and a tool reference for using Google Ads, Meta Ads, and GA4 through the hosted [Ryze AI](https://www.get-ryze.ai/) MCP connector.

## License

[MIT](LICENSE)

· Version 1.0.0

---

<p align="center"><a href="https://www.get-ryze.ai/">Ryze AI</a> · <a href="https://help.get-ryze.ai/">Help Center</a></p>
