"""会话与状态管理：当前数据集、操作记录、结果快照的保存与加载。"""
from __future__ import annotations

import json
import os
import re
from datetime import datetime
from typing import Dict, List, Optional

import pandas as pd

import io_handler
from models import Dataset, FormattingRule, OperationRecord, ResultSnapshot, Workbook

OUTPUT_DIR = os.path.join(os.getcwd(), "output")


class Session:
    def __init__(self) -> None:
        self.start_time = datetime.now()
        self.workbook: Optional[Workbook] = None
        self.worksheet_names: List[str] = []
        self.datasets: Dict[str, Dataset] = {}
        self.current_name: Optional[str] = None
        self.formatting_rule = FormattingRule()
        self.operations: List[OperationRecord] = []
        self.snapshots: List[ResultSnapshot] = []
        self.snapshot_dir = os.path.join(OUTPUT_DIR, "snapshots")
        self.index_file = os.path.join(OUTPUT_DIR, "history_index.json")
        self._load_index()

    # ------------------------------------------------------------ 数据集
    @property
    def current(self) -> Optional[Dataset]:
        if self.current_name is None:
            return None
        return self.datasets.get(self.current_name)

    def add_dataset(self, dataset: Dataset) -> None:
        self.datasets[dataset.name] = dataset

    def set_current(self, name: str) -> None:
        if name not in self.datasets:
            raise KeyError(f"数据集不存在：{name}")
        self.current_name = name

    # ------------------------------------------------------------ 操作记录
    def log(self, operation_type: str, status: str, detail: str = "",
            snapshot_path: Optional[str] = None) -> OperationRecord:
        record = OperationRecord(datetime.now(), operation_type, status, detail, snapshot_path)
        self.operations.append(record)
        return record

    # ------------------------------------------------------------ 快照
    def save_snapshot(self, df: pd.DataFrame, label: str) -> ResultSnapshot:
        os.makedirs(self.snapshot_dir, exist_ok=True)
        now = datetime.now()
        safe_label = re.sub(r'[\\/:*?"<>|\s]+', "_", label).strip("_")[:40] or "结果"
        path = os.path.join(self.snapshot_dir, f"{now:%Y%m%d_%H%M%S_%f}_{safe_label}.csv")
        io_handler.save_csv(df, path)
        snapshot = ResultSnapshot(path, now, label)
        self.snapshots.append(snapshot)
        self._save_index()
        self.log("保存快照", "成功", label, path)
        return snapshot

    def load_snapshot(self, index: int) -> Dataset:
        if index < 0 or index >= len(self.snapshots):
            raise IndexError("快照编号超出范围。")
        snapshot = self.snapshots[index]
        df = io_handler.load_csv(snapshot.file_path)
        name = f"快照{index + 1}_{snapshot.label}"
        dataset = Dataset(name, df, snapshot.file_path)
        self.add_dataset(dataset)
        self.set_current(name)
        self.log("加载快照", "成功", name, snapshot.file_path)
        return dataset

    def _save_index(self) -> None:
        data = [{"file_path": s.file_path, "saved_at": s.saved_at.isoformat(), "label": s.label}
                for s in self.snapshots]
        try:
            os.makedirs(OUTPUT_DIR, exist_ok=True)
            with open(self.index_file, "w", encoding="utf-8") as fh:
                json.dump(data, fh, ensure_ascii=False, indent=2)
        except OSError:
            pass

    def _load_index(self) -> None:
        if not os.path.isfile(self.index_file):
            return
        try:
            with open(self.index_file, "r", encoding="utf-8") as fh:
                data = json.load(fh)
            for item in data:
                if os.path.isfile(item["file_path"]):
                    self.snapshots.append(ResultSnapshot(
                        item["file_path"], datetime.fromisoformat(item["saved_at"]),
                        item.get("label", "")))
        except (OSError, ValueError, KeyError, TypeError):
            self.snapshots = []
