"""Data storage, configuration files, backups and consistency checks."""

from __future__ import annotations

import json
import logging
import shutil
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)


def ensure_directories(paths: Sequence) -> None:
    """Create every directory in ``paths``."""
    for path in paths:
        Path(path).mkdir(parents=True, exist_ok=True)


def save_json(data: Dict, path) -> str:
    """Write a JSON configuration or result file."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    with out.open("w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False, default=str)
    return str(out)


def load_json(path) -> Dict:
    """Read a JSON file."""
    with Path(path).open("r", encoding="utf-8") as handle:
        return json.load(handle)


def load_or_create_config(path, defaults: Dict) -> Dict:
    """Load a JSON configuration; create it from ``defaults`` if it does not exist.

    A corrupted file is backed up and replaced with the defaults.
    """
    config_path = Path(path)
    if not config_path.exists():
        save_json(defaults, config_path)
        return dict(defaults)
    try:
        return load_json(config_path)
    except (json.JSONDecodeError, OSError) as exc:
        logger.error("configuration file %s is unreadable (%s); restoring defaults", config_path, exc)
        backup_file(config_path, config_path.parent)
        save_json(defaults, config_path)
        return dict(defaults)


def save_csv(table: pd.DataFrame, path) -> str:
    """Write a DataFrame as CSV."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(out, index=False)
    return str(out)


def write_text_lines(lines: Sequence[str], path) -> str:
    """Write text lines to a file."""
    out = Path(path)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return str(out)


def backup_file(path, backup_dir) -> Optional[str]:
    """Copy a file into ``backup_dir`` with a timestamp suffix. Returns the backup path."""
    source = Path(path)
    if not source.exists():
        return None
    target_dir = Path(backup_dir)
    target_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target = target_dir / f"{source.stem}_{stamp}{source.suffix}"
    shutil.copy2(source, target)
    return str(target)


def check_result_consistency(result: Dict, population: float, keys: Sequence[str],
                             tolerance: float = 1e-3) -> List[str]:
    """Check finiteness, non-negativity and conservation of the compartment totals."""
    issues: List[str] = []
    arrays = {}
    for key in keys:
        if key not in result:
            issues.append(f"missing series '{key}'")
            continue
        arr = np.asarray(result[key], dtype=float)
        if not np.all(np.isfinite(arr)):
            issues.append(f"series '{key}' contains non-finite values")
        if np.any(arr < -tolerance * population):
            issues.append(f"series '{key}' contains negative values")
        arrays[key] = arr
    if len(arrays) == len(keys) and arrays:
        total = sum(arrays.values())
        deviation = float(np.max(np.abs(total - population))) / float(population)
        if deviation > tolerance:
            issues.append(f"compartment total deviates from N by relative {deviation:.2e}")
    return issues


def check_input_integrity(table: pd.DataFrame, required: Sequence[str]) -> List[str]:
    """Check that required columns exist and contain numeric, non-negative values."""
    issues = []
    for column in required:
        if column not in table.columns:
            issues.append(f"missing column '{column}'")
            continue
        values = pd.to_numeric(table[column], errors="coerce")
        if values.isna().any():
            issues.append(f"column '{column}' has {int(values.isna().sum())} invalid values")
        elif (values < 0).any():
            issues.append(f"column '{column}' contains negative values")
    return issues
