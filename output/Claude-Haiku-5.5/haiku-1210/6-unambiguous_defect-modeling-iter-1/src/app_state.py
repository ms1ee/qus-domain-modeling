"""会话状态、数据集管理与操作历史记录（含 JSON 保存与加载）。"""

import json
import os
from dataclasses import asdict, dataclass, field
from datetime import datetime

import pandas as pd

from cli_utils import ValidationError


def _now_text() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


@dataclass
class HistoryEntry:
    timestamp: str
    operation_type: str
    summary: str
    saved_file_path: str = ""


class OperationHistory:
    """操作历史，最多保留 max_entries 条。"""

    def __init__(self, max_entries: int = 200):
        self.max_entries = max_entries
        self.entries: list = []

    def add(self, operation_type: str, summary: str, saved_file_path: str = "") -> None:
        self.entries.append(HistoryEntry(_now_text(), operation_type, summary, saved_file_path or ""))
        if len(self.entries) > self.max_entries:
            self.entries = self.entries[-self.max_entries:]

    def display(self, entries=None) -> None:
        items = self.entries if entries is None else entries
        if not items:
            print("暂无操作历史记录。")
            return
        print(f"{'序号':<6}{'时间':<21}{'操作类型':<14}摘要 | 保存路径")
        for idx, entry in enumerate(items, 1):
            saved = entry.saved_file_path or "-"
            print(f"{idx:<6}{entry.timestamp:<21}{entry.operation_type:<14}{entry.summary} | {saved}")

    def save(self, path: str) -> None:
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        payload = {
            "max_entries": self.max_entries,
            "entries": [asdict(e) for e in self.entries],
        }
        try:
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, ensure_ascii=False, indent=2)
        except OSError as exc:
            raise ValidationError(f"无法保存历史文件：{exc}")

    @staticmethod
    def load(path: str) -> list:
        try:
            with open(path, "r", encoding="utf-8") as fh:
                payload = json.load(fh)
        except (OSError, json.JSONDecodeError) as exc:
            raise ValidationError(f"无法读取历史文件：{exc}")
        raw_entries = payload.get("entries") if isinstance(payload, dict) else None
        if not isinstance(raw_entries, list):
            raise ValidationError("历史文件格式不正确。")
        result = []
        for item in raw_entries:
            if not isinstance(item, dict):
                continue
            result.append(HistoryEntry(
                timestamp=str(item.get("timestamp", "")),
                operation_type=str(item.get("operation_type", "")),
                summary=str(item.get("summary", "")),
                saved_file_path=str(item.get("saved_file_path", "")),
            ))
        return result


@dataclass
class Session:
    current_menu: str = "main"
    started_at: str = field(default_factory=_now_text)


class AppState:
    """应用全局状态：工作簿、数据集集合、当前数据集、历史记录。"""

    def __init__(self):
        self.session = Session()
        self.history = OperationHistory()
        self.workbook = None
        self.datasets: dict = {}
        self.active_name = None
        self.output_dir = os.path.join(os.getcwd(), "output")

    def unique_name(self, base: str) -> str:
        if base not in self.datasets:
            return base
        index = 2
        while f"{base}_{index}" in self.datasets:
            index += 1
        return f"{base}_{index}"

    def add_dataset(self, base_name: str, df: pd.DataFrame, activate: bool = True) -> str:
        name = self.unique_name(base_name)
        self.datasets[name] = df
        if activate:
            self.active_name = name
        return name

    def require_active(self):
        if self.active_name is None or self.active_name not in self.datasets:
            raise ValidationError("当前没有可用数据集，请先在【数据导入】中导入数据。")
        return self.active_name, self.datasets[self.active_name]

    def record(self, operation_type: str, summary: str, saved_file_path: str = "") -> None:
        self.history.add(operation_type, summary, saved_file_path)

    def ensure_output_dir(self) -> str:
        os.makedirs(self.output_dir, exist_ok=True)
        return self.output_dir
