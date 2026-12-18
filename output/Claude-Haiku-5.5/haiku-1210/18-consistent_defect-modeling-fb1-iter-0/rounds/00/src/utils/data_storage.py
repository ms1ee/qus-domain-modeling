"""Default data path management and comma-separated matrix storage."""

import os

import numpy as np

PROJECT_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
DEFAULT_DATA_PATH = os.path.join(PROJECT_ROOT, "data", "matrix.txt")
STORAGE_DELIMITER = ","


class DataStorageConfig:
    """Holds the default data path and the delimiter used for stored matrices."""

    def __init__(self, defaultDataPath=None, storageDelimiter=STORAGE_DELIMITER):
        self.defaultDataPath = defaultDataPath or DEFAULT_DATA_PATH
        self.storageDelimiter = storageDelimiter

    def default_path(self) -> str:
        return self.defaultDataPath

    def save_matrix(self, A, path=None) -> str:
        """Write A as comma-separated values, one matrix row per line."""
        target = path or self.defaultDataPath
        arr = np.atleast_2d(np.asarray(A, dtype=float))
        directory = os.path.dirname(os.path.abspath(target))
        os.makedirs(directory, exist_ok=True)
        with open(target, "w", encoding="utf-8") as handle:
            for row in arr:
                handle.write(self.storageDelimiter.join(repr(float(v)) for v in row))
                handle.write("\n")
        return target

    def load_matrix(self, path=None) -> np.ndarray:
        """Read a comma-separated matrix file (comments and blank lines ignored)."""
        source = path or self.defaultDataPath
        with open(source, "r", encoding="utf-8") as handle:
            rows = []
            for lineno, raw in enumerate(handle, start=1):
                line = raw.strip()
                if not line or line.startswith("#"):
                    continue
                try:
                    rows.append([float(tok) for tok in line.split(self.storageDelimiter)])
                except ValueError:
                    raise ValueError(f"'{source}': line {lineno} is not numeric")
        if not rows:
            raise ValueError(f"'{source}' contains no matrix data")
        width = len(rows[0])
        if any(len(r) != width for r in rows):
            raise ValueError(f"'{source}' has rows of different lengths")
        return np.array(rows, dtype=float)
