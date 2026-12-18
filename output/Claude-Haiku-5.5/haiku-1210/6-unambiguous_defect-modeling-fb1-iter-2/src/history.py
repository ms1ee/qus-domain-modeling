"""操作历史记录：保存结果文件、维护历史索引、加载与展示。"""
import json
import os
import re
from datetime import datetime

import pandas as pd


class OperationHistory:
    """操作历史管理，历史索引保存为 JSON，结果保存为 CSV。"""

    def __init__(self, storage_dir, max_entries=50):
        if max_entries < 1:
            raise ValueError("历史记录上限必须大于 0。")
        self.storage_dir = storage_dir
        self.results_dir = os.path.join(storage_dir, "results")
        self.index_path = os.path.join(storage_dir, "history.json")
        self.max_entries = max_entries
        os.makedirs(self.results_dir, exist_ok=True)
        self.entries = self._load_index()

    def _load_index(self):
        if not os.path.isfile(self.index_path):
            return []
        try:
            with open(self.index_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            return data if isinstance(data, list) else []
        except (OSError, json.JSONDecodeError):
            return []

    def _save_index(self):
        os.makedirs(self.storage_dir, exist_ok=True)
        with open(self.index_path, "w", encoding="utf-8") as handle:
            json.dump(self.entries, handle, ensure_ascii=False, indent=2)

    def record(self, operation_type, dataset_name, result=None):
        """记录一次操作；若提供 result，则将结果保存为 CSV 文件。"""
        now = datetime.now()
        saved_path = None
        if result is not None:
            safe_op = re.sub(r"[^\w]+", "_", str(operation_type)).strip("_") or "操作"
            file_name = f"{now.strftime('%Y%m%d_%H%M%S_%f')}_{safe_op}.csv"
            saved_path = os.path.join(self.results_dir, file_name)
            result.to_csv(saved_path, index=False, encoding="utf-8-sig")
        entry = {
            "timestamp": now.isoformat(timespec="seconds"),
            "operation_type": str(operation_type),
            "dataset_name": str(dataset_name),
            "saved_result_path": saved_path,
            "row_count": int(len(result)) if result is not None else None,
        }
        self.entries.append(entry)
        while len(self.entries) > self.max_entries:
            old = self.entries.pop(0)
            old_path = old.get("saved_result_path")
            if old_path and os.path.isfile(old_path):
                try:
                    os.remove(old_path)
                except OSError:
                    pass
        self._save_index()
        return entry

    def list_entries(self):
        return list(self.entries)

    def display(self):
        """以表格形式展示历史记录（序号从 1 开始）。"""
        if not self.entries:
            print("暂无历史记录。")
            return
        rows = []
        for number, entry in enumerate(self.entries, start=1):
            path = entry.get("saved_result_path")
            rows.append({
                "序号": number,
                "时间": entry.get("timestamp", ""),
                "操作类型": entry.get("operation_type", ""),
                "数据集": entry.get("dataset_name", ""),
                "结果行数": entry.get("row_count") if entry.get("row_count") is not None else "-",
                "结果文件": os.path.basename(path) if path else "无",
            })
        print(pd.DataFrame(rows).to_string(index=False))

    def load_result(self, index):
        """按序号（从 1 开始）加载历史结果为 DataFrame。"""
        if not 1 <= index <= len(self.entries):
            raise ValueError(f"历史序号超出范围（1-{len(self.entries)}）。")
        path = self.entries[index - 1].get("saved_result_path")
        if not path:
            raise ValueError("该历史记录没有保存结果文件。")
        if not os.path.isfile(path):
            raise ValueError("历史结果文件已不存在。")
        return pd.read_csv(path, encoding="utf-8-sig")
