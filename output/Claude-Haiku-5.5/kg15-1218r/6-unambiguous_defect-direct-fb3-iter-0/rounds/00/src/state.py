"""应用状态管理：当前数据、导入的工作表、格式规则以及历史记录的保存与加载。"""
import datetime
import json
import os

import pandas as pd

RESULT_DIR = "results"


class HistoryManager:
    """历史记录管理：以 JSON 索引记录操作，并将结果数据保存为 CSV 文件。"""

    def __init__(self, directory: str = RESULT_DIR):
        self.directory = directory
        self.index_path = os.path.join(directory, "history.json")
        self.records = self._load_index()

    def _load_index(self) -> list:
        if not os.path.exists(self.index_path):
            return []
        try:
            with open(self.index_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            return data if isinstance(data, list) else []
        except (OSError, json.JSONDecodeError):
            return []

    def _save_index(self) -> None:
        os.makedirs(self.directory, exist_ok=True)
        with open(self.index_path, "w", encoding="utf-8") as f:
            json.dump(self.records, f, ensure_ascii=False, indent=2)

    def add(self, operation: str, summary: str, df: pd.DataFrame = None) -> dict:
        """新增历史记录；若提供 df，则将其保存为 CSV 结果文件。"""
        record_id = max((r["id"] for r in self.records), default=0) + 1
        file_name = None
        if df is not None:
            os.makedirs(self.directory, exist_ok=True)
            file_name = f"result_{record_id:04d}.csv"
            df.to_csv(os.path.join(self.directory, file_name), index=False, encoding="utf-8-sig")
        record = {
            "id": record_id,
            "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "summary": summary,
            "file": file_name,
        }
        self.records.append(record)
        self._save_index()
        return record

    def get(self, record_id: int) -> dict:
        for record in self.records:
            if record["id"] == record_id:
                return record
        raise ValueError(f"未找到编号为 {record_id} 的历史记录")

    def load_dataframe(self, record_id: int) -> pd.DataFrame:
        """加载历史记录中保存的结果数据。"""
        record = self.get(record_id)
        if not record.get("file"):
            raise ValueError("该历史记录没有保存数据结果")
        path = os.path.join(self.directory, record["file"])
        if not os.path.exists(path):
            raise FileNotFoundError(f"历史结果文件不存在: {path}")
        return pd.read_csv(path, encoding="utf-8-sig")


class AppState:
    """应用全局状态。"""

    def __init__(self):
        self.sheets = {}          # 已导入的工作表 {名称: DataFrame}
        self.source_path = None   # 数据来源文件
        self.active_sheet = None  # 当前工作表名称
        self.data = None          # 当前工作数据
        self.format_rules = []    # 导出时应用的格式规则
        self.history = HistoryManager()

    def set_active(self, sheet_name: str) -> None:
        """切换当前工作表。"""
        self.active_sheet = sheet_name
        self.data = self.sheets[sheet_name].copy()

    def has_data(self) -> bool:
        return self.data is not None
