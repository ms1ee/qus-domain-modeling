"""Session state and operation history management."""

import json
import math
import os
from datetime import datetime
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

from .utils import print_dataframe, print_title

MAX_STORED_ROWS = 200


def _scalar(value: Any) -> Any:
    if value is None:
        return None
    if isinstance(value, np.generic):
        value = value.item()
    if isinstance(value, float) and math.isnan(value):
        return None
    if isinstance(value, (bool, int, float, str)):
        return value
    try:
        if pd.isna(value):
            return None
    except (TypeError, ValueError):
        pass
    return str(value)


def _plain(value: Any) -> Any:
    if isinstance(value, dict):
        return {str(k): _plain(v) for k, v in value.items()}
    if isinstance(value, (list, tuple)):
        return [_plain(v) for v in value]
    return _scalar(value)


def serialize_result(result: Any) -> Optional[Dict[str, Any]]:
    """Convert a result (DataFrame, dict or other) into a JSON-friendly structure."""
    if result is None:
        return None
    if isinstance(result, pd.DataFrame):
        head = result.head(MAX_STORED_ROWS)
        return {
            "类型": "表格",
            "字段": [str(c) for c in result.columns],
            "总行数": int(len(result)),
            "行": [[_scalar(v) for v in row] for row in head.itertuples(index=False, name=None)],
        }
    if isinstance(result, dict):
        return {"类型": "字典", "数据": _plain(result)}
    return {"类型": "文本", "数据": str(result)}


class HistoryManager:
    """Records operations and their results; supports viewing, saving and loading."""

    def __init__(self) -> None:
        self.records: List[Dict[str, Any]] = []

    def add(self, operation: str, description: str, result: Any = None) -> None:
        self.records.append({
            "序号": len(self.records) + 1,
            "时间": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "操作": operation,
            "说明": description,
            "结果": serialize_result(result),
        })

    def show_list(self) -> None:
        print_title("操作历史记录")
        if not self.records:
            print("暂无历史记录。")
            return
        table = pd.DataFrame([
            {"序号": r["序号"], "时间": r["时间"], "操作": r["操作"], "说明": r["说明"]}
            for r in self.records
        ])
        print_dataframe(table, max_rows=len(table))

    def show_detail(self, index: int) -> None:
        record = next((r for r in self.records if r["序号"] == index), None)
        if record is None:
            raise ValueError(f"不存在序号为 {index} 的历史记录。")
        print_title(f"历史记录 #{index}：{record['操作']}")
        print(f"时间：{record['时间']}")
        print(f"说明：{record['说明']}")
        result = record.get("结果")
        if not result:
            print("该记录没有保存结果数据。")
            return
        if result.get("类型") == "表格":
            print(f"总行数：{result['总行数']}（最多保存 {MAX_STORED_ROWS} 行）")
            table = pd.DataFrame(result["行"], columns=result["字段"])
            print_dataframe(table, max_rows=50)
        elif result.get("类型") == "字典":
            _print_dict(result["数据"], indent=0)
        else:
            print(result.get("数据"))

    def save(self, path: str) -> None:
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(self.records, handle, ensure_ascii=False, indent=2)

    def load(self, path: str) -> int:
        with open(path, "r", encoding="utf-8") as handle:
            data = json.load(handle)
        if not isinstance(data, list) or not all(isinstance(r, dict) and "操作" in r for r in data):
            raise ValueError("历史记录文件格式无效。")
        self.records = data
        return len(data)


def _print_dict(data: Dict[str, Any], indent: int) -> None:
    pad = "  " * indent
    for key, value in data.items():
        if isinstance(value, dict):
            print(f"{pad}{key}:")
            _print_dict(value, indent + 1)
        else:
            print(f"{pad}{key}: {value}")


class Session:
    """Holds the imported workbook and the currently active worksheet."""

    def __init__(self) -> None:
        self.workbook: Dict[str, pd.DataFrame] = {}
        self.source_path: Optional[str] = None
        self.current_sheet: Optional[str] = None
        self.history = HistoryManager()

    @property
    def current_df(self) -> Optional[pd.DataFrame]:
        if self.current_sheet is None:
            return None
        return self.workbook.get(self.current_sheet)

    def set_current_df(self, df: pd.DataFrame) -> None:
        if self.current_sheet is None:
            raise ValueError("当前没有可替换的工作表。")
        self.workbook[self.current_sheet] = df
