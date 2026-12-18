"""Operation history: recording, saving/loading results and sessions, and display."""
from __future__ import annotations

import json
import os
import re
from datetime import datetime
from typing import List, Optional

import pandas as pd

from src.models import HistoryEntry


class OperationHistory:
    """Keeps the operation history of the current session and persists results."""

    def __init__(self, base_dir: str = "history") -> None:
        self.base_dir = base_dir
        self.results_dir = os.path.join(base_dir, "results")
        self.session_id = datetime.now().strftime("%Y%m%d%H%M%S")
        self.entries: List[HistoryEntry] = []

    def save_result(self, df: pd.DataFrame, label: str) -> str:
        os.makedirs(self.results_dir, exist_ok=True)
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        safe_label = re.sub(r"[^\w\-]+", "_", label).strip("_") or "result"
        path = os.path.join(self.results_dir, f"{stamp}_{safe_label}.csv")
        df.to_csv(path, index=False, encoding="utf-8-sig")
        return os.path.abspath(path)

    def record(self, operation_type: str, dataset_name: str = "", summary: str = "",
               result: Optional[pd.DataFrame] = None,
               saved_path: Optional[str] = None) -> HistoryEntry:
        if saved_path is None and result is not None:
            saved_path = self.save_result(result, operation_type)
        entry = HistoryEntry(operation_type=operation_type, timestamp=datetime.now(),
                             dataset_name=dataset_name, saved_result_path=saved_path,
                             summary=summary)
        self.entries.append(entry)
        return entry

    def show(self) -> None:
        if not self.entries:
            print("暂无操作历史记录。")
            return
        print(f"{'编号':<6}| {'时间':<20}| {'操作类型':<12}| {'数据集':<14}| 摘要 / 结果文件")
        for i, entry in enumerate(self.entries, 1):
            detail = entry.summary
            if entry.saved_result_path:
                detail = f"{detail} [结果: {entry.saved_result_path}]".strip()
            print(f"{i:<6}| {entry.timestamp:%Y-%m-%d %H:%M:%S}| {entry.operation_type:<12}| "
                  f"{entry.dataset_name:<14}| {detail}")

    def get_entry(self, index: int) -> HistoryEntry:
        if index < 1 or index > len(self.entries):
            raise ValueError("历史记录编号不存在。")
        return self.entries[index - 1]

    def load_result(self, index: int) -> pd.DataFrame:
        entry = self.get_entry(index)
        if not entry.saved_result_path or not os.path.isfile(entry.saved_result_path):
            raise ValueError("该历史记录没有可用的结果文件。")
        return pd.read_csv(entry.saved_result_path, encoding="utf-8-sig")

    def save_session(self, path: Optional[str] = None) -> str:
        if path is None:
            path = os.path.join(self.base_dir, f"session_{self.session_id}.json")
        abs_path = os.path.abspath(path)
        os.makedirs(os.path.dirname(abs_path), exist_ok=True)
        payload = [{
            "operation_type": e.operation_type,
            "timestamp": e.timestamp.isoformat(),
            "dataset_name": e.dataset_name,
            "saved_result_path": e.saved_result_path,
            "summary": e.summary,
        } for e in self.entries]
        with open(abs_path, "w", encoding="utf-8") as fh:
            json.dump({"session_id": self.session_id, "entries": payload}, fh,
                      ensure_ascii=False, indent=2)
        return abs_path

    def load_session(self, path: str) -> int:
        if not os.path.isfile(path):
            raise FileNotFoundError(f"历史会话文件不存在：{path}")
        try:
            with open(path, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            loaded = [HistoryEntry(operation_type=item["operation_type"],
                                   timestamp=datetime.fromisoformat(item["timestamp"]),
                                   dataset_name=item.get("dataset_name", ""),
                                   saved_result_path=item.get("saved_result_path"),
                                   summary=item.get("summary", ""))
                      for item in data["entries"]]
        except (ValueError, KeyError, TypeError, json.JSONDecodeError) as exc:
            raise ValueError("历史会话文件格式无效。") from exc
        self.entries.extend(loaded)
        return len(loaded)
