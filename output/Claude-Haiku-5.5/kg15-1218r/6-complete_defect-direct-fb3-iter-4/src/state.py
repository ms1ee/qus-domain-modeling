"""会话状态管理：当前数据、拆分结果、格式化规则与操作历史的保存与加载。"""

import datetime
import json
import math
import os
from dataclasses import dataclass
from typing import Any, Dict, List, Optional

import numpy as np
import pandas as pd

HISTORY_FILE = "history.json"


@dataclass
class HistoryRecord:
    index: int
    time: str
    operation: str
    summary: str
    result: Any = None


def to_jsonable(obj: Any) -> Any:
    """将统计结果转换为可 JSON 序列化的结构。"""
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_jsonable(v) for v in obj]
    if isinstance(obj, np.generic):
        obj = obj.item()
    if obj is None or isinstance(obj, (bool, int, str)):
        return obj
    if isinstance(obj, float):
        return None if (math.isnan(obj) or math.isinf(obj)) else obj
    return str(obj)


class Session:
    """保存程序运行期间的全部状态。"""

    def __init__(self):
        self.source_path: Optional[str] = None
        self.datasets: Dict[str, pd.DataFrame] = {}
        self.working: Dict[str, pd.DataFrame] = {}
        self.current_sheet: Optional[str] = None
        self.preview_rows = 5
        self.format_config: List[dict] = []
        self.split_groups: Dict[str, pd.DataFrame] = {}
        self.split_column: Optional[str] = None
        self.history: List[HistoryRecord] = []

    # ------------------------------------------------ 数据状态
    @property
    def working_df(self) -> Optional[pd.DataFrame]:
        if self.current_sheet is None:
            return None
        return self.working.get(self.current_sheet)

    def require_data(self) -> pd.DataFrame:
        df = self.working_df
        if df is None:
            raise ValueError("尚未导入数据，请先在“数据导入”中导入 Excel 文件。")
        return df

    def set_datasets(self, path: str, datasets: Dict[str, pd.DataFrame]) -> None:
        self.source_path = path
        self.datasets = dict(datasets)
        self.working = {name: df.copy() for name, df in self.datasets.items()}
        self.current_sheet = next(iter(self.datasets))
        self.split_groups = {}
        self.split_column = None

    def switch_sheet(self, name: str) -> None:
        if name not in self.datasets:
            raise ValueError(f"工作表不存在: {name}")
        self.current_sheet = name
        self.split_groups = {}
        self.split_column = None

    def set_working(self, df: pd.DataFrame) -> None:
        self.working[self.current_sheet] = df
        self.split_groups = {}
        self.split_column = None

    def reset_working(self) -> None:
        self.working[self.current_sheet] = self.datasets[self.current_sheet].copy()
        self.split_groups = {}
        self.split_column = None

    # ------------------------------------------------ 历史记录
    def add_history(self, operation: str, summary: str, result: Any = None) -> HistoryRecord:
        record = HistoryRecord(
            index=len(self.history) + 1,
            time=datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            operation=operation,
            summary=summary,
            result=result,
        )
        self.history.append(record)
        return record

    def save_history(self, directory: str) -> int:
        """保存历史记录：history.json 保存索引，结果分别保存为 csv/json/txt。"""
        os.makedirs(directory, exist_ok=True)
        items = []
        for rec in self.history:
            entry = {"index": rec.index, "time": rec.time, "operation": rec.operation,
                     "summary": rec.summary, "result_type": "none", "result_file": None}
            if isinstance(rec.result, pd.DataFrame):
                fname = f"result_{rec.index:04d}.csv"
                rec.result.to_csv(os.path.join(directory, fname), index=False, encoding="utf-8-sig")
                entry.update(result_type="dataframe", result_file=fname)
            elif isinstance(rec.result, (dict, list)):
                fname = f"result_{rec.index:04d}.json"
                with open(os.path.join(directory, fname), "w", encoding="utf-8") as f:
                    json.dump(to_jsonable(rec.result), f, ensure_ascii=False, indent=2)
                entry.update(result_type="json", result_file=fname)
            elif isinstance(rec.result, str):
                fname = f"result_{rec.index:04d}.txt"
                with open(os.path.join(directory, fname), "w", encoding="utf-8") as f:
                    f.write(rec.result)
                entry.update(result_type="text", result_file=fname)
            items.append(entry)
        with open(os.path.join(directory, HISTORY_FILE), "w", encoding="utf-8") as f:
            json.dump({"records": items}, f, ensure_ascii=False, indent=2)
        return len(items)

    def load_history(self, directory: str) -> int:
        """从目录加载历史记录（追加到当前历史之后），返回加载条数。"""
        path = os.path.join(directory, HISTORY_FILE)
        if not os.path.isfile(path):
            raise ValueError("目录中未找到 history.json 历史记录文件。")
        try:
            with open(path, "r", encoding="utf-8") as f:
                payload = json.load(f)
        except (OSError, json.JSONDecodeError) as exc:
            raise ValueError(f"历史记录文件读取失败: {exc}") from exc
        loaded = 0
        for entry in payload.get("records", []):
            result = None
            kind = entry.get("result_type", "none")
            fname = entry.get("result_file")
            if fname:
                fpath = os.path.join(directory, fname)
                if os.path.isfile(fpath):
                    if kind == "dataframe":
                        result = pd.read_csv(fpath, encoding="utf-8-sig")
                    elif kind == "json":
                        with open(fpath, "r", encoding="utf-8") as f:
                            result = json.load(f)
                    elif kind == "text":
                        with open(fpath, "r", encoding="utf-8") as f:
                            result = f.read()
            self.history.append(HistoryRecord(
                index=len(self.history) + 1,
                time=entry.get("time", ""),
                operation=entry.get("operation", ""),
                summary=entry.get("summary", ""),
                result=result,
            ))
            loaded += 1
        return loaded
