"""操作历史记录与结果保存/加载模块。"""

from __future__ import annotations

import datetime as dt
import json
import math
import os
import re
from dataclasses import dataclass, field
from typing import Any

import pandas as pd


@dataclass
class SavedResult:
    file_path: str
    result_type: str
    saved_at: dt.datetime


@dataclass
class HistoryEntry:
    operation_type: str
    timestamp: dt.datetime
    parameters: dict
    result: Any = None
    saved_results: list = field(default_factory=list)


class OperationHistory:
    """有上限的操作历史记录（超出上限时丢弃最早记录）。"""

    def __init__(self, max_entries: int = 100):
        if max_entries <= 0:
            raise ValueError("历史记录上限必须为正整数。")
        self.max_entries = max_entries
        self._entries: list[HistoryEntry] = []

    def add(self, operation_type: str, parameters=None, result=None) -> HistoryEntry:
        entry = HistoryEntry(
            operation_type=operation_type,
            timestamp=dt.datetime.now(),
            parameters=dict(parameters or {}),
            result=result,
        )
        self._entries.append(entry)
        while len(self._entries) > self.max_entries:
            self._entries.pop(0)
        return entry

    def entries(self) -> list:
        return list(self._entries)

    def clear(self) -> None:
        self._entries.clear()

    def __len__(self) -> int:
        return len(self._entries)


def _jsonable(obj):
    """将结果对象转换为可 JSON 序列化的结构。"""
    if obj is None or isinstance(obj, (bool, int, str)):
        return obj
    if isinstance(obj, float):
        return None if math.isnan(obj) or math.isinf(obj) else obj
    if isinstance(obj, pd.DataFrame):
        return _jsonable(obj.reset_index().to_dict(orient="records"))
    if isinstance(obj, dict):
        return {str(k): _jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [_jsonable(v) for v in obj]
    if isinstance(obj, (dt.datetime, dt.date, pd.Timestamp)):
        return obj.isoformat()
    if hasattr(obj, "item"):
        try:
            return _jsonable(obj.item())
        except Exception:
            pass
    return str(obj)


def _safe_filename(name: str) -> str:
    return re.sub(r'[\\/:*?"<>|\s]+', "_", name).strip("_") or "result"


class ResultStore:
    """将历史结果保存到本地目录，并支持列出与加载。"""

    INDEX_FILE = "index.json"

    def __init__(self, directory: str = "saved_results"):
        self.directory = directory

    def _index_path(self) -> str:
        return os.path.join(self.directory, self.INDEX_FILE)

    def _read_index(self) -> list:
        path = self._index_path()
        if not os.path.isfile(path):
            return []
        try:
            with open(path, encoding="utf-8") as f:
                data = json.load(f)
        except (OSError, json.JSONDecodeError):
            return []
        return data if isinstance(data, list) else []

    def _write_index(self, items: list) -> None:
        with open(self._index_path(), "w", encoding="utf-8") as f:
            json.dump(items, f, ensure_ascii=False, indent=2)

    def _unique_path(self, base: str, ext: str) -> str:
        path = os.path.join(self.directory, base + ext)
        counter = 1
        while os.path.exists(path):
            path = os.path.join(self.directory, f"{base}_{counter}{ext}")
            counter += 1
        return path

    def save(self, result_type: str, result, name: str | None = None) -> SavedResult:
        if result is None:
            raise ValueError("没有可保存的结果。")
        os.makedirs(self.directory, exist_ok=True)
        now = dt.datetime.now()
        base = _safe_filename(name or f"{result_type}_{now:%Y%m%d_%H%M%S}")
        if isinstance(result, pd.DataFrame):
            path = self._unique_path(base, ".csv")
            result.to_csv(path, encoding="utf-8-sig", index=True)
            fmt = "csv"
        else:
            path = self._unique_path(base, ".json")
            with open(path, "w", encoding="utf-8") as f:
                json.dump(_jsonable(result), f, ensure_ascii=False, indent=2)
            fmt = "json"
        path = os.path.abspath(path)
        items = self._read_index()
        items.append({
            "filePath": path,
            "resultType": result_type,
            "savedAt": now.isoformat(timespec="seconds"),
            "format": fmt,
        })
        self._write_index(items)
        return SavedResult(file_path=path, result_type=result_type, saved_at=now)

    def list_saved(self) -> list:
        saved = []
        for item in self._read_index():
            try:
                saved_at = dt.datetime.fromisoformat(item.get("savedAt", ""))
            except ValueError:
                saved_at = dt.datetime.now()
            saved.append(SavedResult(
                file_path=item.get("filePath", ""),
                result_type=item.get("resultType", ""),
                saved_at=saved_at,
            ))
        return saved

    def load(self, file_path: str):
        if not os.path.isfile(file_path):
            raise ValueError(f"保存的结果文件不存在：{file_path}")
        if file_path.lower().endswith(".csv"):
            return pd.read_csv(file_path, encoding="utf-8-sig", index_col=0)
        with open(file_path, encoding="utf-8") as f:
            return json.load(f)
