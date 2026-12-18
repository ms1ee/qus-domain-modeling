# Satellite Store Business Planning and Forecasting Tool

A command-line tool for chain restaurant satellite stores. It forecasts order
volumes, analyses cost structure, computes break-even and payback, suggests
operational improvements and exports a Markdown feasibility report with charts.

## Requirements

- Python 3.10+
- pandas
- matplotlib

## Running

From the task root directory:

    python -m src.store_forecasting_tool

## Features

- Create, load and save projects as JSON under `src/data/projects/`.
- Bulk CSV import using `src/data/template.csv` as the column template.
- Range validation, logical consistency prompts and industry benchmarks.
- Three-tier order forecast: exposure -> in-store conversion -> order conversion,
  with platform subsidy and price elasticity effects.
- STL-style decomposition of order volumes for weekdays, weekends and holidays.
- Fixed/variable cost split, tiered cost discounts, contribution margin,
  break-even analysis and payback period.
- Sensitivity ranking of profit drivers and 3-5 improvement suggestions.
- Markdown feasibility report with break-even, sensitivity and volume charts,
  written to the `evaluation/` directory at the task root.

## Package layout

- `core/` - configuration, project model, validation, storage and CSV import.
- `analysis/` - forecasting engine, time-series decomposition and cost analysis.
- `cli/` - interactive command-line interface and report generator.
