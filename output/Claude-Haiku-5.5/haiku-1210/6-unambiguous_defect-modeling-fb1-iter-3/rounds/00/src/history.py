"""Operation history, session management and saving/loading of analysis results."""

from __future__ import annotations

import json
import math
import os
import re
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Any, List, Optional

import numpy as np
import pandas as pd

TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
RESULT_EXTENSIONS = (".xlsx", ".csv", ".json")


@dataclass
class OperationHistoryEntry:
    """One recorded operation."""
    timestamp: str
    operation_type: str
    description: str
    saved_path: Optional[str] = None

    def to_dict(self) -> dict:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict) -> "OperationHistoryEntry":
        return cls(
            timestamp=str(data.get("timestamp", "")),
            operation_type=str(data.get("operation_type", "")),
            description=str(data.get("description", "")),
            saved_path=data.get("saved_path"),
        )


class Session:
    """Current interactive session with its operation history."""

    def __init__(self) -> None:
        self.start_time = datetime.now()
        self.entries: List[OperationHistoryEntry] = []

    def record(self, operation_type: str, description: str,
               saved_path: Optional[str] = None) -> OperationHistoryEntry:
        entry = OperationHistoryEntry(
            timestamp=datetime.now().strftime(TIME_FORMAT),
            operation_type=operation_type,
            description=description,
            saved_path=saved_path,
        )
        self.entries.append(entry)
        return entry

    def save(self, path: str) -> str:
        """Save the session history to a JSON file."""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        payload = {
            "start_time": self.start_time.strftime(TIME_FORMAT),
            "entries": [entry.to_dict() for entry in self.entries],
        }
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        return path


def format_entries(entries: List[OperationHistoryEntry]) -> List[str]:
    """Human-readable lines for history entries."""
    if not entries:
        return ["暂无操作历史记录。"]
    lines = []
    for index, entry in enumerate(entries, 1):
        line = f"{index:>3}. [{entry.timestamp}] {entry.operation_type}: {entry.description}"
        if entry.saved_path:
            line += f" (文件: {entry.saved_path})"
        lines.append(line)
    return lines


def load_history(path: str) -> List[OperationHistoryEntry]:
    """Load history entries from a JSON file saved by Session.save."""
    if not os.path.isfile(path):
        raise ValueError(f"历史记录文件不存在: {path}")
    try:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
    except (ValueError, OSError) as exc:
        raise ValueError(f"无法读取历史记录文件: {exc}")
    raw_entries = data.get("entries", []) if isinstance(data, dict) else data
    if not isinstance(raw_entries, list):
        raise ValueError("历史记录文件格式不正确")
    return [OperationHistoryEntry.from_dict(item) for item in raw_entries if isinstance(item, dict)]


def jsonable(obj: Any) -> Any:
    """Recursively convert an object into JSON-serialisable Python types."""
    if isinstance(obj, dict):
        return {str(k): jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [jsonable(v) for v in obj]
    if isinstance(obj, np.generic):
        return jsonable(obj.item())
    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
    if isinstance(obj, (datetime, pd.Timestamp)):
        return obj.isoformat()
    if obj is None or isinstance(obj, (str, int, bool)):
        return obj
    return str(obj)


def _safe_name(name: str) -> str:
    cleaned = re.sub(r'[\\/:*?"<>|\s]+', "_", str(name)).strip("_")
    return cleaned or "result"


def _timestamp() -> str:
    return datetime.now().strftime("%Y%m%d_%H%M%S")


def save_dataframe(df: pd.DataFrame, output_dir: str, name: str,
                   file_format: str = "xlsx", index: bool = False) -> str:
    """Save a result DataFrame as .xlsx or .csv inside output_dir."""
    os.makedirs(output_dir, exist_ok=True)
    fmt = str(file_format).lower()
    base = f"{_safe_name(name)}_{_timestamp()}"
    if fmt == "xlsx":
        path = os.path.join(output_dir, base + ".xlsx")
        df.to_excel(path, index=index, engine="openpyxl")
    elif fmt == "csv":
        path = os.path.join(output_dir, base + ".csv")
        df.to_csv(path, index=index, encoding="utf-8-sig")
    else:
        raise ValueError("仅支持保存为 xlsx 或 csv 格式")
    return path


def save_json_result(result: Any, output_dir: str, name: str) -> str:
    """Save a result dictionary as a JSON file inside output_dir."""
    os.makedirs(output_dir, exist_ok=True)
    path = os.path.join(output_dir, f"{_safe_name(name)}_{_timestamp()}.json")
    with open(path, "w", encoding="utf-8") as handle:
        json.dump(jsonable(result), handle, ensure_ascii=False, indent=2)
    return path


def load_result_file(path: str) -> pd.DataFrame:
    """Load a saved .xlsx or .csv result file as a DataFrame."""
    if not os.path.isfile(path):
        raise ValueError(f"结果文件不存在: {path}")
    ext = os.path.splitext(path)[1].lower()
    try:
        if ext == ".csv":
            return pd.read_csv(path, encoding="utf-8-sig")
        if ext == ".xlsx":
            return pd.read_excel(path)
    except Exception as exc:
        raise ValueError(f"无法加载结果文件: {exc}")
    raise ValueError("仅支持加载 .xlsx 或 .csv 结果文件（JSON 结果仅供查看）")


def list_result_files(output_dir: str) -> List[str]:
    """List saved result files in the output directory (sorted by name)."""
    if not os.path.isdir(output_dir):
        return []
    files = [os.path.join(output_dir, f) for f in os.listdir(output_dir)
             if os.path.splitext(f)[1].lower() in RESULT_EXTENSIONS]
    return sorted(files)
