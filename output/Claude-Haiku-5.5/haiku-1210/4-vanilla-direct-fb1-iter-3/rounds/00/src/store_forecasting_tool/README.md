# Satellite Store Business Planning and Forecasting System

A command-line tool for chain restaurant feasibility studies. It forecasts daily
order volume, analyses cost structure and profitability, runs break-even and
sensitivity analysis, and exports Markdown feasibility reports.

## Requirements

* Python 3.10+
* pandas
* matplotlib

## Running

From the task root directory:

```
python -m src.store_forecasting_tool
```

## Layout

* `core/project_models.py` - `Project` model, validation, benchmarks, JSON save/load
  (project files are stored in `src/data/projects/`)
* `core/csv_importer.py` - bulk CSV import (template: `src/data/template.csv`)
* `analysis/time_series.py` - simplified STL decomposition and synthetic order history
* `analysis/prediction_engine.py` - three-tier order forecasting with subsidy elasticity
* `analysis/cost_analyzer.py` - cost structure, KPIs, break-even, sensitivity, suggestions
* `cli/report_generator.py` - Markdown report and charts written to `evaluation/`
* `cli/main.py` - interactive menu

## Key defaults

* Platform subsidy rate: 5%
* Price elasticity coefficient: 1.5
* Category influence factor: 1.0
