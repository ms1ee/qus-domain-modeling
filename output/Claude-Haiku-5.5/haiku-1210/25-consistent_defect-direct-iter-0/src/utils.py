"""General helper utilities: logging, directories, text/JSON I/O and checks."""

import json
import logging
from pathlib import Path

import numpy as np


def setup_logging(level=logging.INFO, log_file=None):
    """Configure root logging to console (and optionally a file)."""
    handlers = [logging.StreamHandler()]
    if log_file is not None:
        Path(log_file).parent.mkdir(parents=True, exist_ok=True)
        handlers.append(logging.FileHandler(log_file, encoding="utf-8"))
    logging.basicConfig(
        level=level,
        format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
        handlers=handlers,
        force=True,
    )


def ensure_directories(paths):
    """Create every directory in ``paths`` if it does not exist."""
    for path in paths:
        Path(path).mkdir(parents=True, exist_ok=True)


def write_lines(path, lines):
    """Write a sequence of text lines to ``path`` (UTF-8)."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        handle.write("\n".join(str(line) for line in lines) + "\n")
    return path


def to_serializable(obj):
    """Convert numpy containers/scalars into JSON-serialisable Python objects."""
    if isinstance(obj, dict):
        return {str(k): to_serializable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_serializable(v) for v in obj]
    if isinstance(obj, np.ndarray):
        return obj.tolist()
    if isinstance(obj, np.generic):
        return obj.item()
    return obj


def save_json(obj, path):
    """Save ``obj`` as pretty-printed JSON."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(to_serializable(obj), handle, indent=2, ensure_ascii=False)
    return path


def load_json(path):
    """Load a JSON file and return the decoded object."""
    with open(path, "r", encoding="utf-8") as handle:
        return json.load(handle)


def check_result_consistency(result, N, compartments, tol=1e-6):
    """Check that compartments are non-negative and sum to ``N`` at every day.

    Returns a list of human-readable issue strings (empty if consistent).
    """
    issues = []
    present = [k for k in compartments if k in result]
    if not present:
        return ["no compartments found in result"]
    total = np.zeros_like(np.asarray(result[present[0]], dtype=float))
    for key in present:
        arr = np.asarray(result[key], dtype=float)
        total = total + arr
        if np.any(arr < -1e-9):
            issues.append(f"compartment {key} contains negative values")
        if not np.all(np.isfinite(arr)):
            issues.append(f"compartment {key} contains non-finite values")
    if not np.allclose(total, N, rtol=0.0, atol=tol * abs(N)):
        worst = float(np.max(np.abs(total - N)))
        issues.append(f"population not conserved: max deviation {worst:.6g}")
    return issues
