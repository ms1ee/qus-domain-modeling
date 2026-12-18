"""操作历史记录模块：记录操作、保存与加载历史结果。"""
import json
import os
import re
from dataclasses import asdict, dataclass
from datetime import datetime

import pandas as pd

HISTORY_FILE_NAME = "operation_history.json"
RESULT_DIR_NAME = "results"


@dataclass
class OperationHistoryEntry:
    timestamp: str
    operationType: str
    savedResultPath: str = ""


class OperationHistory:
    """操作历史管理：持久化到 JSON 文件，结果以 CSV 保存。"""

    def __init__(self, base_dir):
        self.base_dir = base_dir
        self.results_dir = os.path.join(base_dir, RESULT_DIR_NAME)
        self.history_file = os.path.join(base_dir, HISTORY_FILE_NAME)
        self.entries = []

    def load(self):
        self.entries = []
        if not os.path.isfile(self.history_file):
            return
        try:
            with open(self.history_file, "r", encoding="utf-8") as f:
                raw = json.load(f)
        except (OSError, json.JSONDecodeError):
            return
        if not isinstance(raw, list):
            return
        for item in raw:
            if isinstance(item, dict) and "timestamp" in item and "operationType" in item:
                self.entries.append(OperationHistoryEntry(
                    timestamp=str(item.get("timestamp", "")),
                    operationType=str(item.get("operationType", "")),
                    savedResultPath=str(item.get("savedResultPath", "") or ""),
                ))

    def save(self):
        os.makedirs(self.base_dir, exist_ok=True)
        with open(self.history_file, "w", encoding="utf-8") as f:
            json.dump([asdict(e) for e in self.entries], f, ensure_ascii=False, indent=2)

    def record(self, operation_type, saved_result_path=""):
        entry = OperationHistoryEntry(
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            operationType=operation_type,
            savedResultPath=saved_result_path or "",
        )
        self.entries.append(entry)
        self.save()
        return entry

    def save_result(self, df, label):
        """将结果保存为 CSV 文件并记录到历史，返回保存路径。"""
        os.makedirs(self.results_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        safe_label = re.sub(r'[\\/*?:"<>|\s]', "_", str(label)).strip("._")[:50] or "result"
        path = os.path.join(self.results_dir, f"{stamp}_{safe_label}.csv")
        df.to_csv(path, index=False, encoding="utf-8-sig")
        self.record("保存结果", os.path.abspath(path))
        return os.path.abspath(path)

    def load_result(self, path):
        if not os.path.isfile(path):
            raise FileNotFoundError(f"历史结果文件不存在：{path}")
        return pd.read_csv(path, encoding="utf-8-sig")
