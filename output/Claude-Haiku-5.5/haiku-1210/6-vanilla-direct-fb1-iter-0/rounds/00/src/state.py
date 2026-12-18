"""Application state, operation history and result persistence."""
from __future__ import annotations

import datetime as dt
import json
import os
import uuid
from typing import Any, Dict, List, Optional, Sequence

import numpy as np
import pandas as pd

from data_loader import load_sheets, validate_file_path

DEFAULT_HISTORY_DIR = os.path.join("outputs", "history")
DEFAULT_EXPORT_DIR = os.path.join("outputs", "export")
INDEX_FILE_NAME = "history_index.json"
PREVIEW_ROWS = 20


class StateError(Exception):
    """Raised for invalid application state or history operations."""


def _json_default(obj: Any) -> Any:
    if isinstance(obj, np.integer):
        return int(obj)
    if isinstance(obj, np.floating):
        return float(obj)
    if isinstance(obj, np.bool_):
        return bool(obj)
    if isinstance(obj, (pd.Timestamp, dt.datetime, dt.date)):
        return obj.isoformat()
    return str(obj)


def load_table_file(file_path: str) -> pd.DataFrame:
    """Load a saved result table from a CSV or Excel file."""
    text = (file_path or "").strip().strip('"').strip("'")
    if not text:
        raise StateError("文件路径不能为空。")
    path = os.path.abspath(os.path.expanduser(text))
    if not os.path.isfile(path):
        raise StateError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        for encoding in ("utf-8-sig", "gbk", "gb18030"):
            try:
                return pd.read_csv(path, encoding=encoding)
            except UnicodeDecodeError:
                continue
            except Exception as exc:
                raise StateError(f"读取CSV文件失败：{exc}") from exc
        raise StateError("无法识别CSV文件编码。")
    if ext in (".xlsx", ".xls"):
        try:
            return pd.read_excel(path)
        except Exception as exc:
            raise StateError(f"读取Excel文件失败：{exc}") from exc
    raise StateError("仅支持 .csv、.xlsx 或 .xls 格式的结果文件。")


class HistoryManager:
    """Records operations and persists their results under a history directory."""

    def __init__(self, base_dir: str = DEFAULT_HISTORY_DIR) -> None:
        self.base_dir = os.path.abspath(base_dir)
        self.records: List[Dict[str, Any]] = []
        self._load_index()

    def _index_path(self) -> str:
        return os.path.join(self.base_dir, INDEX_FILE_NAME)

    def _load_index(self) -> None:
        path = self._index_path()
        if os.path.isfile(path):
            try:
                with open(path, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
                if isinstance(data, list):
                    self.records = [r for r in data if isinstance(r, dict)]
            except (OSError, json.JSONDecodeError):
                self.records = []

    def _save_index(self) -> None:
        os.makedirs(self.base_dir, exist_ok=True)
        with open(self._index_path(), "w", encoding="utf-8") as handle:
            json.dump(self.records, handle, ensure_ascii=False, indent=2, default=_json_default)

    def record(self, operation: str, description: str, result: Any = None) -> Dict[str, Any]:
        """Record an operation; result may be a DataFrame, dict, str or None."""
        os.makedirs(self.base_dir, exist_ok=True)
        record_id = uuid.uuid4().hex[:8]
        timestamp = dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        kind = "none"
        file_name = None
        if isinstance(result, pd.DataFrame):
            kind = "table"
            file_name = f"{record_id}.csv"
            result.to_csv(os.path.join(self.base_dir, file_name), index=False, encoding="utf-8-sig")
        elif isinstance(result, dict):
            kind = "json"
            file_name = f"{record_id}.json"
            with open(os.path.join(self.base_dir, file_name), "w", encoding="utf-8") as handle:
                json.dump(result, handle, ensure_ascii=False, indent=2, default=_json_default)
        elif isinstance(result, str):
            kind = "text"
            file_name = f"{record_id}.txt"
            with open(os.path.join(self.base_dir, file_name), "w", encoding="utf-8") as handle:
                handle.write(result)
        entry = {
            "id": record_id,
            "time": timestamp,
            "operation": operation,
            "description": description,
            "kind": kind,
            "file": file_name,
        }
        self.records.append(entry)
        self._save_index()
        return entry

    def list_records(self) -> List[Dict[str, Any]]:
        return list(self.records)

    def get_record(self, index: int) -> Dict[str, Any]:
        """Return a record by its 1-based position in the history list."""
        if not isinstance(index, int) or index < 1 or index > len(self.records):
            raise StateError("历史记录编号无效。")
        return self.records[index - 1]

    def load_result(self, index: int) -> Any:
        """Load the stored result of a history record."""
        entry = self.get_record(index)
        if entry["file"] is None:
            return None
        path = os.path.join(self.base_dir, entry["file"])
        if not os.path.isfile(path):
            raise StateError("历史结果文件已丢失。")
        if entry["kind"] == "table":
            return pd.read_csv(path, encoding="utf-8-sig")
        if entry["kind"] == "json":
            with open(path, "r", encoding="utf-8") as handle:
                return json.load(handle)
        with open(path, "r", encoding="utf-8") as handle:
            return handle.read()

    def show_record(self, index: int) -> str:
        """Return a printable description of a history record and its content."""
        entry = self.get_record(index)
        lines = [
            f"编号：{index}",
            f"记录ID：{entry['id']}",
            f"时间：{entry['time']}",
            f"操作：{entry['operation']}",
            f"说明：{entry['description']}",
            f"结果类型：{entry['kind']}",
            "-" * 60,
        ]
        if entry["kind"] == "none":
            lines.append("（无结果内容）")
        else:
            content = self.load_result(index)
            if isinstance(content, pd.DataFrame):
                lines.append(f"共 {len(content)} 行，前 {min(PREVIEW_ROWS, len(content))} 行：")
                lines.append(content.head(PREVIEW_ROWS).to_string(index=False))
            elif isinstance(content, dict):
                lines.append(json.dumps(content, ensure_ascii=False, indent=2, default=_json_default))
            elif isinstance(content, str):
                lines.append(content)
        return "\n".join(lines)


class AppState:
    """Holds the imported workbook, the working dataset, formatting rules and history."""

    def __init__(self, history_dir: str = DEFAULT_HISTORY_DIR) -> None:
        self.file_path: Optional[str] = None
        self.sheets: Dict[str, pd.DataFrame] = {}
        self.active_sheet: Optional[str] = None
        self.df: Optional[pd.DataFrame] = None
        self.rules: List[Dict[str, Any]] = []
        self.output_dir: str = DEFAULT_EXPORT_DIR
        self.history = HistoryManager(history_dir)

    def load_workbook(self, file_path: str, sheet_names: Sequence[str]) -> None:
        path = validate_file_path(file_path)
        sheets = load_sheets(path, list(sheet_names))
        self.file_path = path
        self.sheets = sheets
        self.set_active_sheet(next(iter(sheets)))

    def set_active_sheet(self, name: str) -> None:
        if name not in self.sheets:
            raise StateError(f"工作表不存在：{name}")
        self.active_sheet = name
        self.df = self.sheets[name].copy()

    def require_data(self) -> pd.DataFrame:
        if self.df is None:
            raise StateError("请先导入数据（主菜单 1 → 1）。")
        return self.df

    def set_data(self, df: pd.DataFrame) -> None:
        self.df = df
