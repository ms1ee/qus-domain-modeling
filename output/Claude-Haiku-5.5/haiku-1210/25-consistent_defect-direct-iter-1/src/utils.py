"""General utilities: logging, directory handling, text/JSON writers and consistency checks."""
from __future__ import annotations

import json
import logging
from pathlib import Path
from typing import Iterable, List, Mapping

import numpy as np


def setup_logging(level: int = logging.INFO) -> None:
    """Configure root logging once with a readable format."""
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    )


def ensure_directories(paths: Iterable[Path]) -> None:
    """Create every directory in ``paths`` if it does not already exist."""
    for path in paths:
        Path(path).mkdir(parents=True, exist_ok=True)


def write_text(path, text: str) -> Path:
    """Write ``text`` to ``path`` (UTF-8), creating parent directories."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(text, encoding="utf-8")
    return path


def save_json(data: Mapping, path) -> Path:
    """Serialise ``data`` as indented JSON."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False, default=str)
    return path


def load_json(path) -> dict:
    """Load a JSON file, raising ``ValueError`` with a clear message on failure."""
    try:
        with Path(path).open("r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        raise ValueError(f"cannot read JSON file {path}: {exc}") from exc


def check_compartment_consistency(
    result: Mapping,
    population: float,
    keys: Iterable[str] = ("S", "E", "I", "R", "Sq", "Eq", "H"),
    tol: float = 1e-3,
) -> List[str]:
    """Check that compartments are finite, non-negative and sum to the population.

    Returns a list of human-readable issues (empty if the result is consistent).
    """
    issues: List[str] = []
    present = [k for k in keys if k in result and result[k] is not None]
    if not present:
        return ["no compartment arrays present in result"]
    arrays = {k: np.asarray(result[k], dtype=float) for k in present}
    for key, arr in arrays.items():
        if not np.all(np.isfinite(arr)):
            issues.append(f"{key} contains non-finite values")
        if arr.size and np.min(arr) < -1e-6 * max(population, 1.0):
            issues.append(f"{key} has negative values (min {np.min(arr):.3g})")
    total = np.sum(list(arrays.values()), axis=0)
    deviation = float(np.max(np.abs(total - population))) / max(float(population), 1.0)
    if deviation > tol:
        issues.append(f"compartment totals deviate from N by relative {deviation:.3g}")
    return issues
