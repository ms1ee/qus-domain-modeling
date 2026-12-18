"""Session state, operation history and analysis result persistence."""

import json
import os
import re
import uuid
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import Dict, List, Optional

import pandas as pd

from . import config

_INVALID_FILE_CHARS = re.compile(r'[\\/:*?"<>|\s]+')


@dataclass
class HistoryEntry:
    """One operation record in the history."""
    operation_type: str
    timestamp: str
    detail: str = ""
    saved_path: Optional[str] = None


class OperationHistory:
    """Bounded operation history with JSON save/load."""

    def __init__(self, max_entries: int = config.MAX_HISTORY_ENTRIES) -> None:
        if max_entries < 1:
            raise ValueError("历史记录上限必须大于0。")
        self.max_entries = max_entries
        self._entries: List[HistoryEntry] = []

    @property
    def entries(self) -> List[HistoryEntry]:
        return list(self._entries)

    def add(self, operation_type: str, detail: str = "",
            saved_path: Optional[str] = None) -> HistoryEntry:
        entry = HistoryEntry(
            operation_type=operation_type,
            timestamp=datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            detail=detail,
            saved_path=saved_path,
        )
        self._entries.append(entry)
        overflow = len(self._entries) - self.max_entries
        if overflow > 0:
            del self._entries[:overflow]
        return entry

    def save(self, path: str) -> str:
        directory = os.path.dirname(os.path.abspath(path))
        try:
            os.makedirs(directory, exist_ok=True)
            payload = {
                "max_entries": self.max_entries,
                "entries": [asdict(e) for e in self._entries],
            }
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, ensure_ascii=False, indent=2)
        except OSError as exc:
            raise ValueError(f"保存历史记录失败：{exc}") from exc
        return path

    def load(self, path: str) -> int:
        try:
            with open(path, "r", encoding="utf-8") as fh:
                payload = json.load(fh)
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"历史记录文件读取失败：{exc}") from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("entries"), list):
            raise ValueError("历史记录文件格式不正确。")
        entries: List[HistoryEntry] = []
        for item in payload["entries"]:
            if not isinstance(item, dict) or "operation_type" not in item or "timestamp" not in item:
                raise ValueError("历史记录条目格式不正确。")
            entries.append(HistoryEntry(
                operation_type=str(item["operation_type"]),
                timestamp=str(item["timestamp"]),
                detail=str(item.get("detail", "")),
                saved_path=item.get("saved_path"),
            ))
        self._entries = entries[-self.max_entries:]
        return len(self._entries)


class Session:
    """Holds the workbook, loaded worksheets, active data, history and settings."""

    def __init__(self) -> None:
        self.session_id = uuid.uuid4().hex[:12]
        self.started_at = datetime.now()
        self.history = OperationHistory()
        self.workbook_path: Optional[str] = None
        self.file_format: Optional[str] = None
        self.sheet_names: List[str] = []
        self.datasets: Dict[str, pd.DataFrame] = {}
        self.active_sheet: Optional[str] = None
        self.preview_rows: int = config.DEFAULT_PREVIEW_ROWS
        self.formatting_rule = None  # FormattingRule or None
        self.output_dir: str = config.OUTPUT_DIR

    @property
    def has_data(self) -> bool:
        return self.active_sheet is not None and self.active_sheet in self.datasets

    @property
    def active_df(self) -> pd.DataFrame:
        if not self.has_data:
            raise ValueError("当前没有可用数据，请先导入工作表。")
        return self.datasets[self.active_sheet]

    def set_active_df(self, df: pd.DataFrame) -> None:
        if not self.has_data:
            raise ValueError("当前没有可用数据，请先导入工作表。")
        self.datasets[self.active_sheet] = df

    def add_dataset(self, name: str, df: pd.DataFrame) -> str:
        unique = name
        index = 1
        while unique in self.datasets:
            index += 1
            unique = f"{name}_{index}"
        self.datasets[unique] = df
        return unique

    def save_result(self, df: pd.DataFrame, result_type: str) -> str:
        os.makedirs(self.output_dir, exist_ok=True)
        safe = _INVALID_FILE_CHARS.sub("_", result_type).strip("_") or "结果"
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(self.output_dir, f"{safe}_{stamp}.csv")
        try:
            df.to_csv(path, index=False, encoding="utf-8-sig")
        except OSError as exc:
            raise ValueError(f"保存结果失败：{exc}") from exc
        return path

    def load_result(self, path: str) -> pd.DataFrame:
        try:
            return pd.read_csv(path, encoding="utf-8-sig")
        except Exception as exc:  # noqa: BLE001
            raise ValueError(f"读取结果文件失败：{exc}") from exc
