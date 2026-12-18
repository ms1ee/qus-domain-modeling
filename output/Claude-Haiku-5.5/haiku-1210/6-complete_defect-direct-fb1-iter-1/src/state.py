"""Session state, operation history recording, saving and loading."""
from __future__ import annotations

import json
import os
from datetime import datetime
from typing import Any, Dict, List, Optional

import pandas as pd

from src.io_utils import read_dataframe, save_dataframe

DEFAULT_OUTPUT_DIR = "outputs"


class SessionState:
    """Holds the imported workbooks, the working DataFrame and the operation history."""

    def __init__(self, output_dir: str = DEFAULT_OUTPUT_DIR) -> None:
        self.output_dir = os.path.abspath(output_dir)
        self.history_file = os.path.join(self.output_dir, "history.json")
        self.workbook_path: Optional[str] = None
        self.sheets: Dict[str, pd.DataFrame] = {}
        self.current_sheet: Optional[str] = None
        self.df: Optional[pd.DataFrame] = None
        self.format_rules: List[Dict[str, Any]] = []
        self.history: List[Dict[str, Any]] = self._load_history()

    # ----- data management -------------------------------------------------

    def set_workbook(self, path: str, sheets: Dict[str, pd.DataFrame]) -> None:
        if not sheets:
            raise ValueError("没有可用的工作表数据")
        self.workbook_path = path
        self.sheets = dict(sheets)
        self.set_current_sheet(next(iter(self.sheets)))

    def set_current_sheet(self, name: str) -> None:
        if name not in self.sheets:
            raise KeyError(f"工作表不存在: {name}")
        self.current_sheet = name
        self.df = self.sheets[name].copy()

    def require_data(self) -> None:
        if self.df is None:
            raise ValueError("尚未导入数据，请先执行“数据导入”。")

    def status_line(self) -> str:
        if self.df is None:
            return "当前未导入数据"
        return (
            f"当前工作表: {self.current_sheet} | "
            f"{self.df.shape[0]} 行 × {self.df.shape[1]} 列 | "
            f"导出格式规则: {len(self.format_rules)} 条"
        )

    # ----- history ---------------------------------------------------------

    def _load_history(self) -> List[Dict[str, Any]]:
        if not os.path.isfile(self.history_file):
            return []
        try:
            with open(self.history_file, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            return data if isinstance(data, list) else []
        except (OSError, json.JSONDecodeError):
            return []

    def _save_history(self) -> None:
        os.makedirs(self.output_dir, exist_ok=True)
        with open(self.history_file, "w", encoding="utf-8") as fh:
            json.dump(self.history, fh, ensure_ascii=False, indent=2)

    def record(self, operation: str, description: str, df: Optional[pd.DataFrame] = None) -> Dict[str, Any]:
        """Append an operation record; if df is given, its data is saved as an .xlsx file."""
        entry_id = max((e["id"] for e in self.history), default=0) + 1
        file_path = None
        rows = cols = None
        if df is not None:
            file_path = os.path.join(self.output_dir, f"result_{entry_id:04d}.xlsx")
            save_dataframe(df, file_path)
            rows, cols = int(df.shape[0]), int(df.shape[1])
        entry = {
            "id": entry_id,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "description": description,
            "file": file_path,
            "rows": rows,
            "columns": cols,
        }
        self.history.append(entry)
        self._save_history()
        return entry

    def find_entry(self, entry_id: int) -> Dict[str, Any]:
        for entry in self.history:
            if entry["id"] == entry_id:
                return entry
        raise ValueError(f"未找到编号为 {entry_id} 的历史记录")

    def load_entry(self, entry_id: int) -> pd.DataFrame:
        entry = self.find_entry(entry_id)
        path = entry.get("file")
        if not path:
            raise ValueError("该历史记录没有保存数据文件")
        if not os.path.isfile(path):
            raise FileNotFoundError(f"历史数据文件不存在: {path}")
        return read_dataframe(path)
