"""Input integrity, parameter validity and result consistency checks."""

from __future__ import annotations

from dataclasses import dataclass
from typing import List, Mapping, Optional, Tuple

import numpy as np


@dataclass
class DataValidator:
    """Outcome of a single validation check."""

    check_type: str
    passed: bool
    message: str = ""


def check_raw_table(table) -> List[DataValidator]:
    """Input integrity checks on the standardised raw table."""
    if table is None:
        return [DataValidator("input_integrity", False, "no table loaded")]
    results: List[DataValidator] = []
    n_rows = len(table)
    results.append(
        DataValidator("input_integrity", n_rows >= 3, f"{n_rows} valid rows (need >= 3)")
    )
    missing = [c for c in ("date", "cumulative_confirmed") if c not in table.columns]
    results.append(
        DataValidator(
            "required_fields",
            not missing,
            "missing: " + ", ".join(missing) if missing else "all required fields present",
        )
    )
    numeric = [
        c for c in ("cumulative_confirmed", "cumulative_deaths", "cumulative_recovered")
        if c in table.columns
    ]
    negatives = int((table[numeric] < 0).sum().sum()) if numeric else 0
    results.append(
        DataValidator("non_negative_counts", negatives == 0, f"{negatives} negative value(s)")
    )
    diffs = table["cumulative_confirmed"].diff().dropna()
    decreases = int((diffs < 0).sum())
    results.append(
        DataValidator("cumulative_monotonicity", decreases == 0, f"{decreases} decrease(s)")
    )
    dates_sorted = bool(table["date"].is_monotonic_increasing)
    results.append(
        DataValidator(
            "date_order", dates_sorted, "dates ascending" if dates_sorted else "dates not sorted"
        )
    )
    return results


def check_consistency(compartments, population: float, tolerance: Optional[float] = None) -> DataValidator:
    """Result consistency: S + E + I + R must equal N and no compartment may be negative."""
    columns = ["S", "E", "I", "R"]
    totals = compartments[columns].sum(axis=1).to_numpy(dtype=float)
    max_dev = float(np.max(np.abs(totals - float(population))))
    tol = tolerance if tolerance is not None else 1e-6 * float(population)
    nonnegative = bool((compartments[columns].to_numpy(dtype=float) >= 0).all())
    passed = max_dev <= tol and nonnegative
    return DataValidator(
        "compartment_consistency",
        passed,
        f"max |S+E+I+R-N| = {max_dev:.3g}; all compartments non-negative = {nonnegative}",
    )


def check_parameter_values(
    params: Mapping[str, float], bounds: Mapping[str, Tuple[float, float]]
) -> List[DataValidator]:
    """Parameter validity: every value must be finite and inside its bounds."""
    results = []
    for name, (lower, upper) in bounds.items():
        value = params.get(name)
        ok = value is not None and bool(np.isfinite(value)) and lower <= value <= upper
        results.append(
            DataValidator("parameter_validity", ok, f"{name}={value} within [{lower}, {upper}]")
        )
    return results
