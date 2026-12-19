"""操作历史管理：记录、查看、保存与加载历史结果。"""
from __future__ import annotations

import datetime as dt
import json
import os
from typing import Any, Dict, List, Optional

import pandas as pd


class HistoryManager:
    """保存每次操作的记录，支持查看、保存为 JSON（结果数据保存为 CSV）和加载。"""

    def __init__(self) -> None:
        self._records: List[Dict[str, Any]] = []
        self._next_id = 1

    def add(self, operation: str, summary: str, result: Optional[Any] = None) -> int:
        record = {
            "id": self._next_id,
            "time": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "summary": summary,
            "result": result,
        }
        self._records.append(record)
        self._next_id += 1
        return record["id"]

    def records(self) -> List[Dict[str, Any]]:
        return list(self._records)

    def get(self, record_id: int) -> Dict[str, Any]:
        for record in self._records:
            if record["id"] == record_id:
                return record
        raise KeyError(f"未找到编号为 {record_id} 的历史记录。")

    def format_list(self) -> str:
        if not self._records:
            return "暂无历史记录。"
        lines = []
        for record in self._records:
            has_data = "（含结果数据）" if isinstance(record["result"], pd.DataFrame) else ""
            lines.append(
                f"[{record['id']}] {record['time']}  {record['operation']}  "
                f"{record['summary']} {has_data}".rstrip()
            )
        return "\n".join(lines)

    def save(self, path: str) -> str:
        """保存历史记录到 JSON 文件；结果数据保存到同名 *_results 目录的 CSV 文件中。"""
        path = os.path.abspath(path)
        if not path.lower().endswith(".json"):
            path += ".json"
        base = os.path.splitext(path)[0]
        results_dir_name = os.path.basename(base) + "_results"
        results_dir = os.path.join(os.path.dirname(path), results_dir_name)

        items = []
        for record in self._records:
            item = {
                "id": record["id"],
                "time": record["time"],
                "operation": record["operation"],
                "summary": record["summary"],
            }
            result = record["result"]
            if isinstance(result, pd.DataFrame):
                os.makedirs(results_dir, exist_ok=True)
                file_name = f"result_{record['id']}.csv"
                result.to_csv(os.path.join(results_dir, file_name), index=False, encoding="utf-8-sig")
                item["result_file"] = file_name
            items.append(item)

        payload = {
            "version": 1,
            "saved_at": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "results_dir": results_dir_name,
            "records": items,
        }
        try:
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(payload, fh, ensure_ascii=False, indent=2)
        except OSError as exc:
            raise OSError(f"保存历史记录失败：{exc}") from exc
        return path

    def load(self, path: str) -> int:
        """从 JSON 文件加载历史记录，追加到当前历史中，返回加载的条数。"""
        path = os.path.abspath(path)
        if not os.path.isfile(path):
            raise FileNotFoundError(f"历史记录文件不存在：{path}")
        try:
            with open(path, "r", encoding="utf-8") as fh:
                payload = json.load(fh)
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"历史记录文件格式错误：{exc}") from exc

        results_dir = os.path.join(os.path.dirname(path), payload.get("results_dir", ""))
        loaded = 0
        for item in payload.get("records", []):
            result = None
            file_name = item.get("result_file")
            if file_name:
                file_path = os.path.join(results_dir, file_name)
                if os.path.isfile(file_path):
                    result = pd.read_csv(file_path, encoding="utf-8-sig")
            self._records.append({
                "id": self._next_id,
                "time": item.get("time", ""),
                "operation": item.get("operation", ""),
                "summary": item.get("summary", ""),
                "result": result,
            })
            self._next_id += 1
            loaded += 1
        return loaded
