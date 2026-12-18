"""Global configuration values for the matrix decomposition toolkit."""

import os
from dataclasses import dataclass

SUPPORTED_MODELS = ("LU", "QR", "HR", "GR", "URV")

DEFAULT_DECIMAL_PRECISION = 4

_SRC_DIR = os.path.dirname(os.path.abspath(__file__))
DEFAULT_DATA_PATH = os.path.normpath(os.path.join(_SRC_DIR, "..", "data", "matrix.txt"))


@dataclass
class Configuration:
    """Holds the default settings used across the program."""

    defaultDataPath: str = DEFAULT_DATA_PATH
    defaultDecimalPrecision: int = DEFAULT_DECIMAL_PRECISION
