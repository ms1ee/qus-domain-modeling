"""File and data-management helpers: directories, text, JSON, CSV and consistency checks."""

from __future__ import annotations

import json
import logging
import os
from typing import Any, Dict, Iterable, List, Optional

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


def ensure_dir(path: str) -> str:
    """Create a directory (and parents) if it does not exist and return it."""
    os.makedirs(path, exist_ok=True)
    return path


def write_lines(path: str, lines: Iterable[str]) -> str:
    """Write text lines to ``path`` (UTF-8), creating parent directories."""
    directory = os.path.dirname(path)
    if directory:
        ensure_dir(directory)
    with open(path, "w", encoding="utf-8") as handle:
        for line in lines:
            handle.write(f"{line}\n")
    return path


def save_json(data: Dict[str, Any], path: str) -> bool:
    """Save a dictionary as JSON. Returns False if writing fails."""
    try:
        directory = os.path.dirname(path)
        if directory:
            ensure_dir(directory)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(data, handle, indent=2, ensure_ascii=False, default=str)
        return True
    except (OSError, TypeError, ValueError) as exc:
        logger.error("could not save JSON to %s: %s", path, exc)
        return False


def load_json(path: str) -> Optional[Dict[str, Any]]:
    """Load a JSON object from ``path``; returns None if it cannot be read."""
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, dict):
            logger.error("JSON file %s does not contain an object", path)
            return None
        return data
    except (OSError, json.JSONDecodeError) as exc:
        logger.error("could not load JSON from %s: %s", path, exc)
        return None


def save_csv(df: pd.DataFrame, path: str) -> str:
    """Write a DataFrame to CSV without the index."""
    directory = os.path.dirname(path)
    if directory:
        ensure_dir(directory)
    df.to_csv(path, index=False)
    return path


def check_result_consistency(result: Dict[str, Any], population: float,
                             tolerance: Optional[float] = None) -> List[str]:
    """Check a compartment-model result for internal consistency.

    Verifies that the compartments are non-negative, that they have equal
    lengths, and that their sum equals the population at every time point.

    Returns:
        A list of problem descriptions; empty when the result is consistent.
    """
    problems: List[str] = []
    keys = [k for k in ("S", "E", "I", "R") if k in result]
    if not keys:
        return ["no compartment arrays found in result"]
    lengths = {len(np.asarray(result[k])) for k in keys}
    if len(lengths) != 1:
        problems.append("compartment arrays have different lengths")
        return problems
    arrays = np.vstack([np.asarray(result[k], dtype=float) for k in keys])
    if np.any(arrays < -1e-9):
        problems.append("negative compartment values detected")
    if not np.all(np.isfinite(arrays)):
        problems.append("non-finite compartment values detected")
    tol = tolerance if tolerance is not None else max(1e-6 * float(population), 1e-6)
    deviation = np.max(np.abs(arrays.sum(axis=0) - float(population)))
    if deviation > tol:
        problems.append(f"population not conserved: max deviation {deviation:.6g}")
    return problems
