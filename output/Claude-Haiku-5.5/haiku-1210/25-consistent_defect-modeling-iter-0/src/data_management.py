"""Data storage, backup and result consistency utilities."""

from __future__ import annotations

import json
import math
import shutil
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd


def to_json_safe(obj):
    """Convert numpy and non-finite values into JSON-serialisable objects."""
    if isinstance(obj, dict):
        return {str(k): to_json_safe(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_json_safe(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return to_json_safe(obj.tolist())
    if isinstance(obj, np.generic):
        return obj.item()
    if isinstance(obj, float) and not math.isfinite(obj):
        return str(obj)
    return obj


def save_json(data, path) -> Path:
    """Write ``data`` as pretty-printed JSON."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        json.dump(to_json_safe(data), handle, indent=2, ensure_ascii=False)
    return path


def load_json(path):
    """Read a JSON file."""
    with Path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def write_lines(lines, path) -> Path:
    """Write a sequence of text lines to a UTF-8 file."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as handle:
        handle.write("\n".join(str(line) for line in lines) + "\n")
    return path


def write_dataframe_csv(df: pd.DataFrame, path) -> Path:
    """Write a DataFrame as CSV."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    df.to_csv(path, index=False, float_format="%.6f")
    return path


def backup_file(path, backup_dir) -> Path | None:
    """Copy ``path`` into ``backup_dir`` with a timestamp suffix; None if missing."""
    path = Path(path)
    if not path.exists():
        return None
    backup_dir = Path(backup_dir)
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target = backup_dir / f"{path.stem}_{stamp}{path.suffix}"
    shutil.copy2(path, target)
    return target


def check_result_consistency(result: dict, population: float, compartments, tolerance: float = 1e-6) -> list[str]:
    """Return a list of consistency issues for a simulation result."""
    issues: list[str] = []
    present = []
    for key in compartments:
        if key not in result:
            issues.append(f"missing compartment '{key}'")
            continue
        arr = np.asarray(result[key], dtype=float)
        present.append(key)
        if not np.all(np.isfinite(arr)):
            issues.append(f"'{key}' contains non-finite values")
        if arr.size and float(arr.min()) < -1e-9:
            issues.append(f"'{key}' has negative values (min {arr.min():.4g})")
    if present:
        total = sum(np.asarray(result[k], dtype=float) for k in present)
        deviation = float(np.max(np.abs(total - population))) if np.size(total) else 0.0
        if deviation > tolerance * max(1.0, float(population)):
            issues.append(f"total population drifts by up to {deviation:.4g}")
    return issues
