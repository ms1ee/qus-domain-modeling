"""Satellite Store Business Planning and Forecasting System.

Package layout:
    core/      - project models, benchmarks, validation, JSON persistence, CSV import
    analysis/  - order forecasting engine, STL-style time series, cost and profit analysis
    cli/       - command-line interface and Markdown feasibility report generation
"""

__all__ = ["core", "analysis", "cli"]
