"""历史记录管理：保存、列出、查看与加载处理结果。"""
import json
import os
from datetime import datetime

import pandas as pd


class HistoryManager:
    def __init__(self, base_dir: str):
        self.data_dir = os.path.join(base_dir, "history")
        self.index_path = os.path.join(self.data_dir, "index.json")
        os.makedirs(self.data_dir, exist_ok=True)
        self.records = self._read_index()

    def _read_index(self) -> list:
        if not os.path.isfile(self.index_path):
            return []
        try:
            with open(self.index_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            return data if isinstance(data, list) else []
        except (OSError, json.JSONDecodeError):
            return []

    def _write_index(self) -> None:
        with open(self.index_path, "w", encoding="utf-8") as handle:
            json.dump(self.records, handle, ensure_ascii=False, indent=2)

    def add(self, operation: str, summary: str, df: pd.DataFrame) -> dict:
        new_id = max((record["id"] for record in self.records), default=0) + 1
        file_name = f"result_{new_id:04d}.csv"
        df.to_csv(os.path.join(self.data_dir, file_name), index=False, encoding="utf-8-sig")
        record = {
            "id": new_id,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "summary": summary,
            "rows": int(len(df)),
            "columns": int(len(df.columns)),
            "file": file_name,
        }
        self.records.append(record)
        self._write_index()
        return record

    def get_record(self, record_id: int) -> dict:
        for record in self.records:
            if record["id"] == record_id:
                return record
        raise ValueError(f"未找到编号为 {record_id} 的历史记录。")

    def load(self, record_id: int) -> pd.DataFrame:
        record = self.get_record(record_id)
        path = os.path.join(self.data_dir, record["file"])
        if not os.path.isfile(path):
            raise FileNotFoundError(f"历史结果文件缺失：{record['file']}")
        return pd.read_csv(path, encoding="utf-8-sig")

    def display(self) -> None:
        if not self.records:
            print("暂无历史记录。")
            return
        table = pd.DataFrame(self.records)[["id", "time", "operation", "summary", "rows", "columns"]]
        table = table.rename(columns={
            "id": "编号", "time": "保存时间", "operation": "操作",
            "summary": "说明", "rows": "行数", "columns": "列数",
        })
        print(table.to_string(index=False))
