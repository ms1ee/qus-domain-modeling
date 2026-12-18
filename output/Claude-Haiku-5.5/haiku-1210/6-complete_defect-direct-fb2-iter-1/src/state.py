"""Operation history management and result persistence."""
import json
import os
from datetime import datetime
from typing import Any, Dict, List, Optional

import pandas as pd


class HistoryManager:
    """Keeps a history of operations and their result snapshots."""

    def __init__(self) -> None:
        self._entries: List[Dict[str, Any]] = []
        self._next_id = 1

    def add(self, operation: str, description: str, data: Optional[pd.DataFrame] = None) -> int:
        """Record an operation; returns the new history entry id."""
        entry_id = self._next_id
        self._next_id += 1
        self._entries.append({
            "id": entry_id,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "description": description,
            "data": data.copy() if data is not None else None,
        })
        return entry_id

    def __len__(self) -> int:
        return len(self._entries)

    def get(self, entry_id: int) -> Dict[str, Any]:
        for entry in self._entries:
            if entry["id"] == entry_id:
                return entry
        raise ValueError(f"未找到编号为 {entry_id} 的历史记录。")

    def format_entries(self) -> List[str]:
        """Human-readable lines describing every history entry."""
        lines = []
        for entry in self._entries:
            data = entry["data"]
            shape = f"{data.shape[0]}行×{data.shape[1]}列" if data is not None else "无数据"
            lines.append(
                f"[{entry['id']}] {entry['time']} | {entry['operation']} | "
                f"{entry['description']} | {shape}"
            )
        return lines

    def save_result(self, entry_id: int, path: str) -> str:
        """Save the result data of a history entry to .xlsx or .csv."""
        entry = self.get(entry_id)
        if entry["data"] is None:
            raise ValueError("该历史记录没有可保存的数据。")
        return save_dataframe(entry["data"], path)

    def export_log(self, path: str) -> str:
        """Export the history metadata (without data) as JSON."""
        records = [{k: v for k, v in e.items() if k != "data"} for e in self._entries]
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(records, handle, ensure_ascii=False, indent=2)
        return path


def save_dataframe(df: pd.DataFrame, path: str) -> str:
    """Save a DataFrame as .xlsx (default) or .csv; returns the written path."""
    ext = os.path.splitext(path)[1].lower()
    if not ext:
        path = path + ".xlsx"
        ext = ".xlsx"
    if ext not in (".xlsx", ".csv"):
        raise ValueError("仅支持保存为 .xlsx 或 .csv 文件。")
    directory = os.path.dirname(os.path.abspath(path))
    os.makedirs(directory, exist_ok=True)
    if ext == ".csv":
        df.to_csv(path, index=False, encoding="utf-8-sig")
    else:
        with pd.ExcelWriter(path, engine="openpyxl") as writer:
            df.to_excel(writer, sheet_name="结果", index=False)
    return path


def load_dataframe(path: str) -> pd.DataFrame:
    """Load a previously saved result file (.xlsx/.xls/.csv)."""
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        try:
            return pd.read_csv(path, encoding="utf-8-sig")
        except UnicodeDecodeError:
            return pd.read_csv(path, encoding="gbk")
    if ext in (".xlsx", ".xls"):
        engine = "openpyxl" if ext == ".xlsx" else None
        try:
            return pd.read_excel(path, engine=engine)
        except Exception as exc:
            raise ValueError(f"无法读取结果文件: {exc}") from exc
    raise ValueError("结果文件仅支持 .xlsx、.xls 或 .csv 格式。")
