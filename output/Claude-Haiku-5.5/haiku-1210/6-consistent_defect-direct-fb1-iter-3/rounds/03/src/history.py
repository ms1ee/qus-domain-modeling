"""操作历史记录：记录、查看、结果保存、历史文件保存与加载。"""

import json
import os
from datetime import datetime

import pandas as pd


class HistoryManager:
    def __init__(self, base_dir):
        self.base_dir = base_dir
        self.results_dir = os.path.join(base_dir, "results")
        self.entries = []

    def _next_id(self):
        return max((e["id"] for e in self.entries), default=0) + 1

    def record(self, operation, summary, result_df=None):
        """记录一次操作；若提供结果数据则保存为 CSV 文件。"""
        entry_id = self._next_id()
        result_path = None
        if result_df is not None:
            os.makedirs(self.results_dir, exist_ok=True)
            result_path = os.path.join(self.results_dir, f"result_{entry_id:04d}.csv")
            result_df.to_csv(result_path, index=False, encoding="utf-8-sig")
        entry = {
            "id": entry_id,
            "time": datetime.now().isoformat(timespec="seconds"),
            "operation": operation,
            "summary": summary,
            "result_path": result_path,
        }
        self.entries.append(entry)
        return entry

    def show(self):
        if not self.entries:
            print("暂无历史记录。")
            return
        print(f"{'编号':<6}{'时间':<22}{'操作':<16}{'摘要'}")
        for e in self.entries:
            has_result = "有结果" if e.get("result_path") else ""
            print(f"{e['id']:<6}{e['time']:<22}{e['operation']:<16}{e['summary']} {has_result}")

    def show_result(self, entry_id, limit=100):
        entry = next((e for e in self.entries if e["id"] == entry_id), None)
        if entry is None:
            raise ValueError("未找到该编号的历史记录。")
        path = entry.get("result_path")
        if not path or not os.path.isfile(path):
            raise ValueError("该历史记录没有可用的结果数据。")
        df = pd.read_csv(path, encoding="utf-8-sig")
        if df.empty:
            print("结果数据为空。")
            return
        print(df.head(limit).to_string(index=False))
        if len(df) > limit:
            print(f"... 仅显示前 {limit} 行，共 {len(df)} 行。")

    def save(self, path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"entries": self.entries}, f, ensure_ascii=False, indent=2)
        return path

    def load(self, path):
        if not os.path.isfile(path):
            raise FileNotFoundError(f"历史记录文件不存在：{path}")
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        entries = data.get("entries") if isinstance(data, dict) else None
        if not isinstance(entries, list):
            raise ValueError("历史记录文件格式不正确。")
        self.entries = entries
        return len(entries)
