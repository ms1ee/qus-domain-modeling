"""Session state, operation history and saved analysis results."""
import json
import os
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime

import pandas as pd

from fileutils import safe_stem, unique_path

TIME_FORMAT = "%Y-%m-%d %H:%M:%S"
DEFAULT_MAX_HISTORY = 200


def now_text():
    return datetime.now().strftime(TIME_FORMAT)


@dataclass
class HistoryEntry:
    timestamp: str
    operation_type: str
    status: str
    result_path: str = ""


@dataclass
class AnalysisResult:
    result_type: str
    saved_file_path: str
    created_at: str


class OperationHistory:
    """Bounded list of operation records with JSON save/load."""

    def __init__(self, max_entries=DEFAULT_MAX_HISTORY):
        if max_entries <= 0:
            raise ValueError("历史记录上限必须大于 0")
        self.max_entries = max_entries
        self._entries = []

    @property
    def entries(self):
        return list(self._entries)

    def add(self, operation_type, status, result_path=""):
        entry = HistoryEntry(now_text(), operation_type, status, result_path or "")
        self._entries.append(entry)
        overflow = len(self._entries) - self.max_entries
        if overflow > 0:
            del self._entries[:overflow]
        return entry

    def save(self, path):
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        payload = {
            "maxEntries": self.max_entries,
            "entries": [asdict(entry) for entry in self._entries],
        }
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
        return path

    def load(self, path):
        if not os.path.isfile(path):
            raise FileNotFoundError(f"历史记录文件不存在: {path}")
        try:
            with open(path, encoding="utf-8") as fh:
                payload = json.load(fh)
            entries = [HistoryEntry(**item) for item in payload.get("entries", [])]
        except (json.JSONDecodeError, TypeError, AttributeError) as exc:
            raise ValueError("历史记录文件格式不正确") from exc
        self._entries = entries[-self.max_entries:]
        return len(self._entries)


class ToolSession:
    """Holds all state of one interactive session."""

    def __init__(self, output_dir=None):
        self.session_id = uuid.uuid4().hex[:12]
        self.started_at = now_text()
        self.language = "zh-CN"
        self.output_dir = output_dir or os.path.join(os.getcwd(), "output")
        self.history = OperationHistory()
        self.workbook_path = None
        self.sheet_names = []
        self.datasets = {}
        self.active_name = None
        self.results = []
        self.formatting_rule = None

    # ----- workbook / dataset state -----
    def set_workbook(self, path, sheet_names):
        self.workbook_path = os.path.abspath(path)
        self.sheet_names = list(sheet_names)

    @property
    def workbook_sheet_count(self):
        return len(self.sheet_names)

    def add_dataset(self, name, df, make_active=True):
        base = str(name) if str(name) else "数据集"
        unique = base
        index = 1
        while unique in self.datasets:
            index += 1
            unique = f"{base}_{index}"
        self.datasets[unique] = df.copy()
        if make_active or self.active_name is None:
            self.active_name = unique
        return unique

    def active_df(self):
        if self.active_name is None:
            return None
        return self.datasets.get(self.active_name)

    def set_active_df(self, df):
        if self.active_name is None:
            raise ValueError("当前没有活动数据集")
        self.datasets[self.active_name] = df

    # ----- results -----
    def register_result(self, result_type, path):
        record = AnalysisResult(result_type, path, now_text())
        self.results.append(record)
        return record

    def save_table(self, df, base_name, result_type, index=False):
        os.makedirs(self.output_dir, exist_ok=True)
        stem = safe_stem(base_name) or "结果"
        path = unique_path(self.output_dir, stem, ".xlsx")
        df.to_excel(path, index=index, engine="openpyxl")
        self.register_result(result_type, path)
        return path
