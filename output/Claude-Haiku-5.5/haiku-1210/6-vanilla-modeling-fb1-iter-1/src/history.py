"""操作历史记录的记录、展示、结果保存/加载以及历史文件的保存/加载。"""
import json
import os
import re
from datetime import datetime

import pandas as pd

REQUIRED_KEYS = ("timestamp", "operationType", "resultPath")


class OperationHistory:
    def __init__(self, result_dir="outputs"):
        self.result_dir = result_dir
        self.entries = []

    def record(self, operation_type, result_path=""):
        entry = {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "operationType": str(operation_type),
            "resultPath": str(result_path or ""),
        }
        self.entries.append(entry)
        return entry

    def save_result(self, df, operation_type):
        """将结果保存为 Excel 文件并记录到历史中，返回文件路径。"""
        os.makedirs(self.result_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        safe_name = re.sub(r"[^\w]+", "_", str(operation_type)) or "result"
        path = os.path.join(self.result_dir, f"{safe_name}_{stamp}.xlsx")
        df.to_excel(path, index=False, engine="openpyxl")
        self.record(operation_type, path)
        return path

    def show(self):
        if not self.entries:
            print("暂无历史记录。")
            return
        print(f"{'编号':<6}{'时间':<22}{'操作类型':<16}结果路径")
        for i, entry in enumerate(self.entries, 1):
            print(f"{i:<6}{entry['timestamp']:<22}{entry['operationType']:<16}{entry['resultPath']}")

    def get_entry(self, index):
        if not self.entries:
            raise ValueError("暂无历史记录")
        if not 1 <= index <= len(self.entries):
            raise ValueError(f"历史记录编号无效，请输入 1-{len(self.entries)}")
        return self.entries[index - 1]

    def load_result(self, index):
        """读取指定历史记录（编号从1开始）的结果文件。"""
        entry = self.get_entry(index)
        path = entry["resultPath"]
        if not path or not os.path.isfile(path):
            raise FileNotFoundError("该记录没有可用的结果文件")
        return pd.read_excel(path)

    def save_history(self, path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"entries": self.entries}, f, ensure_ascii=False, indent=2)
        return path

    def load_history(self, path):
        if not path or not os.path.isfile(path):
            raise FileNotFoundError(f"历史记录文件不存在: {path}")
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except json.JSONDecodeError:
            raise ValueError("历史记录文件不是有效的 JSON 格式")
        entries = data.get("entries") if isinstance(data, dict) else data
        if not isinstance(entries, list):
            raise ValueError("历史记录文件格式不正确")
        for entry in entries:
            if not isinstance(entry, dict) or any(k not in entry for k in REQUIRED_KEYS):
                raise ValueError("历史记录文件格式不正确")
        self.entries = [{k: str(e[k]) for k in REQUIRED_KEYS} for e in entries]
        return len(self.entries)
