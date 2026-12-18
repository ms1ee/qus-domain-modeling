"""会话状态与操作历史管理模块。"""
from __future__ import annotations

import datetime as _dt
import json
import os
from dataclasses import dataclass
from typing import Dict, List, Optional

import pandas as pd

HISTORY_FILE_NAME = "history.json"
HISTORY_DATA_DIR = "history_data"


@dataclass
class HistoryRecord:
    record_id: int
    timestamp: str
    operation: str
    summary: str
    data: Optional[pd.DataFrame] = None


class HistoryManager:
    """操作历史记录的添加、查看、保存与加载。"""

    def __init__(self) -> None:
        self._records: List[HistoryRecord] = []
        self._next_id = 1

    @property
    def records(self) -> List[HistoryRecord]:
        return list(self._records)

    def add(self, operation: str, summary: str,
            data: Optional[pd.DataFrame] = None) -> HistoryRecord:
        timestamp = _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S")
        return self._append(timestamp, operation, summary, data)

    def _append(self, timestamp: str, operation: str, summary: str,
                data: Optional[pd.DataFrame]) -> HistoryRecord:
        record = HistoryRecord(
            record_id=self._next_id,
            timestamp=timestamp,
            operation=operation,
            summary=summary,
            data=data.copy() if data is not None else None,
        )
        self._next_id += 1
        self._records.append(record)
        return record

    def get(self, record_id: int) -> HistoryRecord:
        for record in self._records:
            if record.record_id == record_id:
                return record
        raise KeyError(f"未找到编号为 {record_id} 的历史记录。")

    def show(self) -> None:
        if not self._records:
            print("暂无历史记录。")
            return
        print(f"{'编号':<6}{'时间':<21}{'操作':<16}{'含结果数据':<10}摘要")
        for record in self._records:
            has_data = "是" if record.data is not None else "否"
            print(f"{record.record_id:<6}{record.timestamp:<21}{record.operation:<16}"
                  f"{has_data:<10}{record.summary}")

    def save(self, directory: str) -> str:
        """保存历史记录到目录：history.json 与 history_data/ 下的结果 CSV。返回 JSON 路径。"""
        os.makedirs(directory, exist_ok=True)
        data_dir = os.path.join(directory, HISTORY_DATA_DIR)
        os.makedirs(data_dir, exist_ok=True)
        entries = []
        for record in self._records:
            entry = {
                "record_id": record.record_id,
                "timestamp": record.timestamp,
                "operation": record.operation,
                "summary": record.summary,
                "data_file": None,
            }
            if record.data is not None:
                file_name = f"record_{record.record_id}.csv"
                record.data.to_csv(os.path.join(data_dir, file_name),
                                   index=False, encoding="utf-8-sig")
                entry["data_file"] = os.path.join(HISTORY_DATA_DIR, file_name)
            entries.append(entry)
        json_path = os.path.join(directory, HISTORY_FILE_NAME)
        payload = {
            "version": 1,
            "saved_at": _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "records": entries,
        }
        with open(json_path, "w", encoding="utf-8") as handle:
            json.dump(payload, handle, ensure_ascii=False, indent=2)
        return json_path

    def load(self, json_path: str) -> int:
        """从 JSON 文件加载历史记录（追加到当前历史），返回加载的记录数。"""
        if not os.path.isfile(json_path):
            raise FileNotFoundError(f"历史记录文件不存在：{json_path}")
        with open(json_path, "r", encoding="utf-8") as handle:
            try:
                payload = json.load(handle)
            except json.JSONDecodeError as exc:
                raise ValueError("历史记录文件格式不正确。") from exc
        if not isinstance(payload, dict) or not isinstance(payload.get("records"), list):
            raise ValueError("历史记录文件格式不正确。")
        base_dir = os.path.dirname(os.path.abspath(json_path))
        count = 0
        for entry in payload["records"]:
            data = None
            relative = entry.get("data_file")
            if relative:
                csv_path = os.path.join(base_dir, relative)
                if os.path.isfile(csv_path):
                    data = pd.read_csv(csv_path, encoding="utf-8-sig")
            self._append(entry.get("timestamp", ""), entry.get("operation", ""),
                         entry.get("summary", ""), data)
            count += 1
        return count


class SessionState:
    """命令行会话状态：数据集、当前工作表、格式化规则、历史记录等。"""

    def __init__(self) -> None:
        self.datasets: Dict[str, pd.DataFrame] = {}
        self.active_name: Optional[str] = None
        self.source_path: Optional[str] = None
        self.format_rules: dict = {}
        self.history = HistoryManager()
        self.preview_rows: int = 10
        self.output_dir: str = "output"

    def has_data(self) -> bool:
        return self.active_name is not None and self.active_name in self.datasets

    def active_df(self) -> pd.DataFrame:
        if not self.has_data():
            raise RuntimeError("尚未导入数据，请先执行“数据导入”。")
        return self.datasets[self.active_name]

    def set_active_df(self, df: pd.DataFrame) -> None:
        if not self.has_data():
            raise RuntimeError("尚未导入数据，请先执行“数据导入”。")
        self.datasets[self.active_name] = df
