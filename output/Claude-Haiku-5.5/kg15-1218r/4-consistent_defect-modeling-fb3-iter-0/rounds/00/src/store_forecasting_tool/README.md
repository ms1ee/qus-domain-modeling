# Satellite Store Business Planning and Forecasting System

A command-line tool for chain restaurant satellite stores.

## Features

- Create, load and save store projects (JSON files in `src/data/projects/`).
- Bulk import of store data from CSV using `src/data/template.csv`.
- Range checks, logical consistency prompts and industry benchmark comparison.
- Order volume forecasting chain:
  exposure (location factor) -> in-store conversion (category match)
  -> order conversion (platform subsidy and price elasticity).
- STL-style decomposition of weekday / weekend / holiday fluctuation curves.
- Cost structure analysis (fixed vs. variable), contribution margin,
  tiered cost rules, break-even analysis and sensitivity ranking.
- Improvement suggestions (3-5 items) generated from the data.
- Markdown feasibility report written to `evaluation/`, with the break-even
  chart saved as a PNG next to it.

## Running

From the task root:

```
python -m src.store_forecasting_tool
```

## Requirements

Python 3.10+, `pandas`, `matplotlib`.

## Conventions

- Rates are entered as percentages in the CLI and stored as fractions.
- Monetary amounts are in CNY per month unless stated otherwise.
- A payback period of `-1.0` means the store does not pay back under the
  current assumptions.
