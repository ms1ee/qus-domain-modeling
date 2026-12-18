"""操作历史记录管理：记录操作、保存与加载历史结果及历史记录文件。"""
import datetime
import json
import os

import pandas as pd


class HistoryManager:
    """管理操作历史。结果数据以 CSV 形式保存在 outputs/results 目录下。"""

    def __init__(self, base_dir="outputs"):
        self.base_dir = base_dir
        self.results_dir = os.path.join(base_dir, "results")
        self.records = []

    def _next_id(self):
        return max((record["id"] for record in self.records), default=0) + 1

    def add_record(self, operation, summary, df=None):
        """新增一条历史记录；若提供 df，则同时保存结果文件。"""
        record_id = self._next_id()
        result_path = None
        if df is not None:
            os.makedirs(self.results_dir, exist_ok=True)
            result_path = os.path.join(self.results_dir, f"result_{record_id:03d}.csv")
            df.to_csv(result_path, index=False, encoding="utf-8-sig")
        record = {
            "id": record_id,
            "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": str(operation),
            "summary": str(summary),
            "result_path": result_path,
        }
        self.records.append(record)
        return record

    def get_record(self, record_id):
        for record in self.records:
            if record["id"] == record_id:
                return record
        raise ValueError(f"未找到编号为 {record_id} 的历史记录")

    def load_result(self, record_id):
        """加载某条历史记录保存的结果数据。"""
        record = self.get_record(record_id)
        path = record.get("result_path")
        if not path or not os.path.isfile(path):
            raise ValueError("该历史记录没有可用的结果文件")
        return pd.read_csv(path, encoding="utf-8-sig")

    def save_history(self, path=None):
        """将历史记录保存为 JSON 文件，返回文件路径。"""
        path = path or os.path.join(self.base_dir, "history.json")
        folder = os.path.dirname(os.path.abspath(path))
        os.makedirs(folder, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump({"records": self.records}, handle, ensure_ascii=False, indent=2)
        return path

    def load_history(self, path):
        """从 JSON 文件加载历史记录（替换当前记录），返回记录数量。"""
        if not path or not os.path.isfile(path):
            raise ValueError("历史记录文件不存在")
        try:
            with open(path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"历史记录文件读取失败：{exc}") from exc
        records = data.get("records") if isinstance(data, dict) else None
        if not isinstance(records, list):
            raise ValueError("历史记录文件格式不正确")
        for record in records:
            if not isinstance(record, dict) or "id" not in record or "operation" not in record:
                raise ValueError("历史记录文件内容不完整")
        self.records = sorted(records, key=lambda item: item["id"])
        return len(self.records)
