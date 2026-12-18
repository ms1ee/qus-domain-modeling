"""Operation history: records, result saving, loading and display."""
import json
import os
from datetime import datetime
from typing import Dict, List, Optional

import pandas as pd

import exporter


class HistoryManager:
    def __init__(self, directory: str = "history_data") -> None:
        self.directory = directory
        self.index_path = os.path.join(directory, "index.json")
        self.records: List[Dict] = []
        self._load_index()

    def _load_index(self) -> None:
        if os.path.isfile(self.index_path):
            try:
                with open(self.index_path, "r", encoding="utf-8") as f:
                    data = json.load(f)
                if isinstance(data, list):
                    self.records = data
            except (OSError, json.JSONDecodeError):
                self.records = []

    def _save_index(self) -> None:
        os.makedirs(self.directory, exist_ok=True)
        with open(self.index_path, "w", encoding="utf-8") as f:
            json.dump(self.records, f, ensure_ascii=False, indent=2)

    def add_record(self, operation: str, summary: str,
                   df: Optional[pd.DataFrame] = None) -> Dict:
        """Record an operation; optionally save its result data as CSV."""
        record_id = max((r["id"] for r in self.records), default=0) + 1
        result_file = None
        if df is not None:
            os.makedirs(self.directory, exist_ok=True)
            result_file = os.path.join(self.directory, f"result_{record_id}.csv")
            df.to_csv(result_file, index=False, encoding="utf-8-sig")
        record = {
            "id": record_id,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "summary": summary,
            "result_file": result_file,
        }
        self.records.append(record)
        self._save_index()
        return record

    def list_records(self) -> List[Dict]:
        return list(self.records)

    def get_record(self, record_id: int) -> Dict:
        for record in self.records:
            if record["id"] == record_id:
                return record
        raise ValueError(f"历史记录编号 {record_id} 不存在。")

    def load_result(self, record_id: int) -> pd.DataFrame:
        record = self.get_record(record_id)
        result_file = record.get("result_file")
        if not result_file or not os.path.isfile(result_file):
            raise ValueError("该记录没有可用的结果数据。")
        return pd.read_csv(result_file, encoding="utf-8-sig")

    def export_result(self, record_id: int, path: str) -> str:
        df = self.load_result(record_id)
        if path.lower().endswith(".xlsx"):
            return exporter.export_dataframe_excel(df, path)
        return exporter.export_dataframe_csv(df, path)
