"""Data management: JSON configuration I/O, validation checks, backups and text output."""

import json
import logging
import shutil
from datetime import datetime
from pathlib import Path

import numpy as np
import pandas as pd

from models.isolation_seir_model import IsolationSEIRModel
from models.seir_model import SEIRModel
from models.si_model import SIModel
from models.sir_model import SIRModel
from models.spatial_brownian_model import SpatialBrownianModel

logger = logging.getLogger(__name__)

REQUIRED_RAW_COLUMNS = (
    "date",
    "cumulative_confirmed",
    "cumulative_deaths",
    "cumulative_recovered",
)


def _json_default(obj):
    """Serialise numpy and path objects that the json module cannot handle."""
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, np.generic):
        return obj.item()
    if isinstance(obj, Path):
        return str(obj)
    return str(obj)


def save_json(data, path):
    """Write ``data`` as indented UTF-8 JSON, creating parent directories."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(data, handle, indent=2, ensure_ascii=False, default=_json_default)
    return path


def load_json(path):
    """Read a JSON file. Returns None (and logs) if it is missing or malformed."""
    path = Path(path)
    try:
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    except (OSError, json.JSONDecodeError) as exc:
        logger.warning("Cannot load JSON %s: %s", path, exc)
        return None


def backup_file(path, backup_dir):
    """Copy ``path`` into ``backup_dir`` with a timestamp suffix.

    Returns the backup path, or None when the source does not exist.
    """
    path = Path(path)
    if not path.exists():
        return None
    backup_dir = Path(backup_dir)
    backup_dir.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    target = backup_dir / f"{path.stem}_{stamp}{path.suffix}"
    shutil.copy2(path, target)
    return target


def write_text_lines(path, lines):
    """Write a list of strings as UTF-8 text lines."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(str(line) for line in lines) + "\n")
    return path


def validate_raw_table(frame):
    """Integrity checks on the (column-matched) raw table.

    Returns a list of human-readable issues; an empty list means no problems.
    """
    issues = []
    if frame is None:
        return ["no data loaded"]
    if len(frame) == 0:
        issues.append("table has no rows")
    for column in REQUIRED_RAW_COLUMNS:
        if column not in frame.columns:
            issues.append(f"missing column: {column}")
    for column, count in frame.isna().sum().items():
        if count:
            issues.append(f"{column}: {int(count)} missing values")
    for column in REQUIRED_RAW_COLUMNS[1:]:
        if column not in frame.columns:
            continue
        values = pd.to_numeric(frame[column], errors="coerce")
        if (values < 0).any():
            issues.append(f"{column}: contains negative values")
        if (values.diff().dropna() < 0).any():
            issues.append(f"{column}: cumulative series decreases")
    if "date" in frame.columns and frame["date"].duplicated().any():
        issues.append("date: duplicate dates present")
    return issues


def validate_configuration(configuration):
    """Check parameter validity by constructing each model with its settings.

    Returns a list of issue strings (empty when all parameter sets are valid).
    """
    issues = []
    constructors = {
        "SI": SIModel,
        "SIR": SIRModel,
        "SEIR": SEIRModel,
        "ISOLATION": IsolationSEIRModel,
        "SPATIAL": SpatialBrownianModel,
    }
    for name, constructor in constructors.items():
        section = configuration.get(name)
        if section is None:
            issues.append(f"{name}: missing configuration section")
            continue
        try:
            constructor(section)
        except ValueError as exc:
            issues.append(f"{name}: {exc}")
    return issues


def check_result_consistency(result, population, keys=("S", "E", "I", "R"), tolerance=1e-3):
    """Verify simulation output: equal lengths, finiteness, non-negativity and conservation.

    Returns a list of issues; an empty list means the result is consistent.
    """
    issues = []
    present = [key for key in keys if key in result]
    if not present:
        return ["no compartment arrays found"]
    arrays = {key: np.asarray(result[key], dtype=float) for key in present}
    if len({arr.size for arr in arrays.values()}) > 1:
        issues.append("compartment arrays have different lengths")
    for key, arr in arrays.items():
        if not np.all(np.isfinite(arr)):
            issues.append(f"{key} contains non-finite values")
        elif np.any(arr < -tolerance * population):
            issues.append(f"{key} contains negative values")
    total = sum(arrays.values())
    deviation = float(np.max(np.abs(total - population))) / population
    if deviation > tolerance:
        issues.append(f"population not conserved: max relative deviation {deviation:.2e}")
    return issues
