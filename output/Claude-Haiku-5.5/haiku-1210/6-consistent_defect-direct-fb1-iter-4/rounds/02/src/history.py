"""操作历史管理：记录操作、保存/加载历史结果、展示历史。"""

import json
import os
from datetime import datetime

import pandas as pd


class HistoryManager:
    """操作历史记录管理器。历史日志保存为 JSON，结果数据保存为 CSV。"""

    def __init__(self, base_dir=None):
        self.base_dir = base_dir or os.path.join(os.getcwd(), "history_data")
        self.results_dir = os.path.join(self.base_dir, "results")
        self.log_path = os.path.join(self.base_dir, "history.json")
        self.records = self._load_log()

    def _load_log(self):
        if not os.path.isfile(self.log_path):
            return []
        try:
            with open(self.log_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            return data if isinstance(data, list) else []
        except (OSError, json.JSONDecodeError):
            return []

    def _save_log(self):
        os.makedirs(self.base_dir, exist_ok=True)
        with open(self.log_path, "w", encoding="utf-8") as handle:
            json.dump(self.records, handle, ensure_ascii=False, indent=2)

    def record(self, operation, summary, result=None):
        """记录一次操作；若 result 为 DataFrame 则同时保存结果文件。"""
        record_id = max((r["id"] for r in self.records), default=0) + 1
        result_file = None
        if isinstance(result, pd.DataFrame):
            os.makedirs(self.results_dir, exist_ok=True)
            result_file = os.path.join(self.results_dir, f"result_{record_id}.csv")
            result.to_csv(result_file, index=False, encoding="utf-8-sig")
        entry = {
            "id": record_id,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "summary": summary,
            "result_file": result_file,
        }
        self.records.append(entry)
        self._save_log()
        return entry

    def list_records(self):
        return list(self.records)

    def get_record(self, record_id):
        for entry in self.records:
            if entry["id"] == record_id:
                return entry
        raise KeyError(f"历史记录不存在：{record_id}")

    def load_result(self, record_id):
        """加载指定历史记录的结果数据。"""
        entry = self.get_record(record_id)
        path = entry.get("result_file")
        if not path or not os.path.isfile(path):
            raise ValueError("该历史记录没有可加载的结果数据。")
        return pd.read_csv(path, encoding="utf-8-sig")

    def show(self):
        """以表格形式展示操作历史。"""
        if not self.records:
            print("暂无操作历史。")
            return
        table = pd.DataFrame([
            {
                "编号": r["id"],
                "时间": r["time"],
                "操作": r["operation"],
                "摘要": r["summary"],
                "含结果数据": "是" if r.get("result_file") else "否",
            }
            for r in self.records
        ])
        print(table.to_string(index=False))
