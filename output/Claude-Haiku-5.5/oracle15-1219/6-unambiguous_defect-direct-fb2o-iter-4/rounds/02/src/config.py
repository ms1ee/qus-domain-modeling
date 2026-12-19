"""全局配置常量。"""
from __future__ import annotations

from pathlib import Path

DEFAULT_PREVIEW_ROWS = 10
MAX_PREVIEW_ROWS = 500
PRINT_MAX_ROWS = 50
DEFAULT_DECIMALS = 2
MAX_DECIMALS = 10
DEFAULT_BINS = 10
MAX_BINS = 100
DEFAULT_ZSCORE_THRESHOLD = 3.0
DEFAULT_IQR_MULTIPLIER = 1.5
DEFAULT_DATE_FORMAT = "%Y-%m-%d"

HISTORY_DIR = Path("history")
HISTORY_FILE = HISTORY_DIR / "history.pkl"
EXPORT_DIR = Path("output")

SUPPORTED_EXCEL_SUFFIXES = (".xlsx", ".xls")

DELIMITER_LABELS = {
    ",": "逗号 ,",
    ";": "分号 ;",
    " ": "空格",
    "\t": "Tab 制表符",
}
