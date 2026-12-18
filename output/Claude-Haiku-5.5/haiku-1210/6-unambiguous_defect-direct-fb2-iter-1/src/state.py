"""应用状态管理：工作簿、当前数据、格式化规则与操作历史（支持保存、加载与显示）。"""
from __future__ import annotations

import json
import os
from datetime import datetime
from typing import Any, Dict, List, Optional

import pandas as pd


class DataNotLoadedError(Exception):
    """当前没有可用数据时抛出。"""

    def __init__(self) -> None:
        super().__init__("当前没有可用数据，请先在【数据导入】中导入Excel文件。")


class AppState:
    """保存程序运行期间的全部状态。"""

    HISTORY_FILE = "history.json"
    RESULTS_DIR = "results"

    def __init__(self, output_dir: str = "output") -> None:
        self.output_dir = output_dir
        self.source_path: Optional[str] = None
        self.workbook: Dict[str, pd.DataFrame] = {}
        self.current_sheet: Optional[str] = None
        self.df: Optional[pd.DataFrame] = None
        self.preview_rows: int = 5
        self.format_rules: List[Dict[str, Any]] = []
        self.history: List[Dict[str, Any]] = []
        self._load_history()

    # ------------------------------------------------------------ 路径
    @property
    def history_path(self) -> str:
        return os.path.join(self.output_dir, self.HISTORY_FILE)

    @property
    def results_dir(self) -> str:
        return os.path.join(self.output_dir, self.RESULTS_DIR)

    # ------------------------------------------------------------ 数据
    def require_df(self) -> pd.DataFrame:
        if self.df is None:
            raise DataNotLoadedError()
        return self.df

    def set_workbook(self, path: str, workbook: Dict[str, pd.DataFrame]) -> None:
        if not workbook:
            raise ValueError("没有可导入的工作表数据。")
        self.source_path = path
        self.workbook = dict(workbook)
        self.current_sheet = next(iter(self.workbook))
        self.df = self.workbook[self.current_sheet].copy()

    def sync_current(self) -> None:
        """将当前工作表的修改同步回工作簿字典。"""
        if self.df is not None and self.current_sheet is not None:
            self.workbook[self.current_sheet] = self.df

    def switch_sheet(self, name: str) -> None:
        if name not in self.workbook:
            raise ValueError(f"工作表「{name}」不存在。")
        self.sync_current()
        self.current_sheet = name
        self.df = self.workbook[name].copy()

    def set_current(self, df: pd.DataFrame, operation: str, detail: str) -> None:
        """更新当前数据并记录到历史（同时保存结果文件）。"""
        self.df = df
        self.add_history(operation, detail, df)

    # ------------------------------------------------------------ 历史
    def add_history(self, operation: str, detail: str,
                    df: Optional[pd.DataFrame] = None) -> Dict[str, Any]:
        record_id = max((record["id"] for record in self.history), default=0) + 1
        result_file: Optional[str] = None
        if df is not None:
            os.makedirs(self.results_dir, exist_ok=True)
            stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
            result_file = os.path.join(self.results_dir, f"result_{record_id}_{stamp}.csv")
            df.to_csv(result_file, index=False, encoding="utf-8-sig")
        record = {
            "id": record_id,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "detail": detail,
            "result_file": result_file,
        }
        self.history.append(record)
        self._save_history()
        return record

    def find_record(self, record_id: int) -> Optional[Dict[str, Any]]:
        for record in self.history:
            if record["id"] == record_id:
                return record
        return None

    def load_result(self, record_id: int) -> pd.DataFrame:
        record = self.find_record(record_id)
        if record is None:
            raise ValueError(f"不存在编号为 {record_id} 的历史记录。")
        result_file = record.get("result_file")
        if not result_file:
            raise ValueError("该历史记录没有保存数据结果。")
        if not os.path.isfile(result_file):
            raise ValueError(f"历史结果文件不存在：{result_file}")
        return pd.read_csv(result_file, encoding="utf-8-sig")

    def _save_history(self) -> None:
        os.makedirs(self.output_dir, exist_ok=True)
        with open(self.history_path, "w", encoding="utf-8") as handle:
            json.dump(self.history, handle, ensure_ascii=False, indent=2, default=str)

    def _load_history(self) -> None:
        if not os.path.isfile(self.history_path):
            return
        try:
            with open(self.history_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            self.history = data if isinstance(data, list) else []
        except (OSError, json.JSONDecodeError):
            self.history = []
