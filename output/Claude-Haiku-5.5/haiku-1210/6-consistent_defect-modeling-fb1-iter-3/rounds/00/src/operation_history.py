"""操作历史管理模块：记录操作、保存结果、加载历史结果。"""
from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import List, Optional

import pandas as pd

DEFAULT_MAX_ENTRIES = 50
INDEX_FILE_NAME = "history_index.json"


@dataclass
class HistoryEntry:
    """历史记录条目。"""
    timestamp: str
    operation_type: str
    result_reference: str
    dataset_name: str = ""
    row_count: int = 0


class OperationHistory:
    """操作历史：最多保留 max_entries 条记录，结果以 CSV 形式保存在 store_dir。"""

    def __init__(self, store_dir: str, max_entries: int = DEFAULT_MAX_ENTRIES):
        self.store_dir = os.path.abspath(store_dir)
        self.max_entries = max_entries
        self.entries: List[HistoryEntry] = []
        os.makedirs(self.store_dir, exist_ok=True)
        self.load_index()

    @property
    def index_path(self) -> str:
        return os.path.join(self.store_dir, INDEX_FILE_NAME)

    def add(self, operation_type: str, result: Optional[pd.DataFrame] = None,
            dataset_name: str = "") -> HistoryEntry:
        """添加一条历史记录；若提供结果则保存为 CSV。"""
        now = datetime.now()
        reference = ""
        row_count = 0
        if result is not None:
            file_name = f"result_{now.strftime('%Y%m%d_%H%M%S_%f')}.csv"
            reference = os.path.join(self.store_dir, file_name)
            result.to_csv(reference, index=False, encoding="utf-8-sig")
            row_count = len(result)
        entry = HistoryEntry(
            timestamp=now.isoformat(timespec="seconds"),
            operation_type=operation_type,
            result_reference=reference,
            dataset_name=dataset_name or "",
            row_count=row_count,
        )
        self.entries.append(entry)
        while len(self.entries) > self.max_entries:
            old = self.entries.pop(0)
            if old.result_reference and os.path.isfile(old.result_reference):
                try:
                    os.remove(old.result_reference)
                except OSError:
                    pass
        self.save_index()
        return entry

    def list_entries(self) -> List[HistoryEntry]:
        """返回历史记录列表副本。"""
        return list(self.entries)

    def load_result(self, entry: HistoryEntry) -> pd.DataFrame:
        """加载历史条目保存的结果数据。"""
        if not entry.result_reference:
            raise ValueError("该历史记录没有保存结果数据。")
        if not os.path.isfile(entry.result_reference):
            raise FileNotFoundError("历史结果文件已不存在。")
        return pd.read_csv(entry.result_reference, encoding="utf-8-sig")

    def save_index(self, path: Optional[str] = None) -> str:
        """将历史索引保存为 JSON 文件。"""
        target = path or self.index_path
        with open(target, "w", encoding="utf-8") as fh:
            json.dump([asdict(e) for e in self.entries], fh, ensure_ascii=False, indent=2)
        return target

    def load_index(self, path: Optional[str] = None) -> None:
        """从 JSON 文件加载历史索引，忽略不存在或已损坏的记录。"""
        source = path or self.index_path
        if not os.path.isfile(source):
            return
        try:
            with open(source, "r", encoding="utf-8") as fh:
                raw = json.load(fh)
        except (OSError, json.JSONDecodeError):
            return
        loaded: List[HistoryEntry] = []
        for item in raw if isinstance(raw, list) else []:
            try:
                loaded.append(HistoryEntry(
                    timestamp=str(item.get("timestamp", "")),
                    operation_type=str(item.get("operation_type", "")),
                    result_reference=str(item.get("result_reference", "")),
                    dataset_name=str(item.get("dataset_name", "")),
                    row_count=int(item.get("row_count", 0)),
                ))
            except (AttributeError, TypeError, ValueError):
                continue
        self.entries = loaded[-self.max_entries:]
