"""Operation history records and result snapshot save/load."""
import json
import os
import re
from datetime import datetime

import pandas as pd

DEFAULT_MAX_ENTRIES = 50


class OperationHistory:
    """Keeps a bounded list of operation records, optionally persisted as JSON."""

    def __init__(self, max_entries=DEFAULT_MAX_ENTRIES, storage_path=None):
        self.max_entries = max_entries
        self.storage_path = storage_path
        self.records = []
        self._load()

    def add(self, operation_type, parameters, snapshot_path=None):
        """Append a history record (timestamp, operationType, parameters, snapshot)."""
        record = {
            "timestamp": datetime.now().isoformat(timespec="seconds"),
            "operationType": operation_type,
            "parameters": parameters,
            "snapshot": snapshot_path,
        }
        self.records.append(record)
        if len(self.records) > self.max_entries:
            del self.records[: len(self.records) - self.max_entries]
        self._save()
        return record

    def save_snapshot(self, df, label, out_dir):
        """Save the current result as a CSV snapshot and record it in history."""
        os.makedirs(out_dir, exist_ok=True)
        safe_label = re.sub(r'[\\/:*?"<>|\s]+', "_", str(label).strip()) or "result"
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.abspath(os.path.join(out_dir, f"snapshot_{stamp}_{safe_label}.csv"))
        df.to_csv(path, index=False, encoding="utf-8-sig")
        self.add("保存快照", f"label={label}", snapshot_path=path)
        return path

    @staticmethod
    def load_snapshot(path):
        """Load a previously saved snapshot file (.csv or .xlsx) into a DataFrame."""
        if not path or not os.path.isfile(path):
            raise ValueError("快照文件不存在，请检查路径。")
        lower = path.lower()
        try:
            if lower.endswith(".csv"):
                return pd.read_csv(path, encoding="utf-8-sig")
            if lower.endswith((".xlsx", ".xls")):
                return pd.read_excel(path)
        except Exception as exc:
            raise ValueError(f"读取快照失败：{exc}")
        raise ValueError("快照仅支持 csv 或 xlsx 格式。")

    def _save(self):
        if not self.storage_path:
            return
        directory = os.path.dirname(os.path.abspath(self.storage_path))
        os.makedirs(directory, exist_ok=True)
        with open(self.storage_path, "w", encoding="utf-8") as handle:
            json.dump(self.records, handle, ensure_ascii=False, indent=2)

    def _load(self):
        if not self.storage_path or not os.path.isfile(self.storage_path):
            return
        try:
            with open(self.storage_path, "r", encoding="utf-8") as handle:
                data = json.load(handle)
            if isinstance(data, list):
                self.records = data[-self.max_entries:]
        except (OSError, ValueError):
            self.records = []
