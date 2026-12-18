"""操作历史记录、历史结果保存/加载与操作日志管理。"""

import datetime
import json
import os
from typing import Any, Dict, List, Optional

import pandas as pd

import exporter


class HistoryManager:
    """管理操作历史记录，支持结果数据的保存、加载与展示。"""

    def __init__(self) -> None:
        self._records: List[Dict[str, Any]] = []
        self._next_id = 1

    def add(self, operation: str, description: str, result: Optional[pd.DataFrame] = None) -> int:
        """新增一条历史记录，返回记录编号。"""
        record = {
            "id": self._next_id,
            "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "description": description,
            "result": result.copy() if result is not None else None,
        }
        self._records.append(record)
        self._next_id += 1
        return record["id"]

    def list_records(self) -> List[Dict[str, Any]]:
        """返回所有记录的摘要信息（不含数据）。"""
        summary = []
        for rec in self._records:
            summary.append(
                {
                    "id": rec["id"],
                    "time": rec["time"],
                    "operation": rec["operation"],
                    "description": rec["description"],
                    "has_result": rec["result"] is not None,
                }
            )
        return summary

    def get(self, record_id: int) -> Dict[str, Any]:
        """按编号获取历史记录。"""
        for rec in self._records:
            if rec["id"] == record_id:
                return rec
        raise ValueError(f"未找到编号为 {record_id} 的历史记录。")

    def save_result(self, record_id: int, path: str) -> str:
        """将指定历史记录的结果数据保存为 .xlsx 或 .csv 文件。"""
        rec = self.get(record_id)
        if rec["result"] is None:
            raise ValueError("该历史记录没有可保存的结果数据。")
        return exporter.export_dataframe(rec["result"], path)

    def load_result(self, path: str, operation: str = "加载历史结果") -> int:
        """从 .xlsx 或 .csv 文件加载结果数据并作为新的历史记录保存。"""
        if not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在：{path}")
        ext = os.path.splitext(path)[1].lower()
        try:
            if ext in (".xlsx", ".xls"):
                df = pd.read_excel(path)
            elif ext == ".csv":
                df = pd.read_csv(path, encoding="utf-8-sig")
            else:
                raise ValueError("仅支持加载 .xlsx、.xls 或 .csv 格式的结果文件。")
        except ValueError:
            raise
        except Exception as exc:
            raise ValueError(f"加载结果文件失败：{exc}") from exc
        return self.add(operation, f"从文件加载：{os.path.basename(path)}", df)

    def save_log(self, path: str) -> str:
        """将操作日志（不含数据）保存为 JSON 文件。"""
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        meta = [
            {
                "id": rec["id"],
                "time": rec["time"],
                "operation": rec["operation"],
                "description": rec["description"],
            }
            for rec in self._records
        ]
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(meta, fh, ensure_ascii=False, indent=2)
        return os.path.abspath(path)

    def load_log(self, path: str) -> int:
        """从 JSON 日志文件加载操作记录（仅恢复摘要），返回加载条数。"""
        if not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在：{path}")
        try:
            with open(path, "r", encoding="utf-8") as fh:
                meta = json.load(fh)
        except json.JSONDecodeError as exc:
            raise ValueError("日志文件格式错误，无法解析。") from exc
        if not isinstance(meta, list):
            raise ValueError("日志文件格式错误：内容应为记录列表。")
        count = 0
        for item in meta:
            if not isinstance(item, dict):
                continue
            self._records.append(
                {
                    "id": self._next_id,
                    "time": str(item.get("time", "")),
                    "operation": str(item.get("operation", "")),
                    "description": str(item.get("description", "")),
                    "result": None,
                }
            )
            self._next_id += 1
            count += 1
        return count
