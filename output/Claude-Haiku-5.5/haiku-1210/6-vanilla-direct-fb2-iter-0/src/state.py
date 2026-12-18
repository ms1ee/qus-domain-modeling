"""会话状态管理：当前数据集、格式化规则、操作历史、结果保存与加载。"""
from __future__ import annotations

import datetime as dt
import json
import os
import re

import numpy as np
import pandas as pd

DEFAULT_OUTPUT_DIR = "output"
_SAFE_NAME = re.compile(r'[\\/:*?"<>|\s]+')


def _json_default(obj):
    if isinstance(obj, np.generic):
        return obj.item()
    if isinstance(obj, dt.date):
        return str(obj)
    if isinstance(obj, pd.DataFrame):
        return obj.to_dict(orient="records")
    return str(obj)


class Session:
    """保存程序运行期间的全部状态。"""

    def __init__(self, output_dir: str = DEFAULT_OUTPUT_DIR):
        self.output_dir = output_dir
        self.datasets: dict[str, pd.DataFrame] = {}
        self.current_sheet: str | None = None
        self.source_path: str | None = None
        self.format_rules: list = []
        self.history: list = []
        self.last_result = None
        self.last_result_label = ""

    @property
    def has_data(self) -> bool:
        return self.current_sheet is not None and self.current_sheet in self.datasets

    @property
    def df(self) -> pd.DataFrame | None:
        return self.datasets[self.current_sheet] if self.has_data else None

    def set_dataframe(self, df: pd.DataFrame, operation: str) -> None:
        """替换当前工作表数据并记录操作历史。"""
        if self.current_sheet is None:
            raise ValueError("尚未导入数据。")
        self.datasets[self.current_sheet] = df
        self.record(operation, f"{len(df)} 行 × {df.shape[1]} 列")

    def record(self, operation: str, detail: str = "") -> None:
        """追加一条操作历史并写入 history.json。"""
        entry = {
            "时间": dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "操作": operation,
            "详情": detail,
        }
        self.history.append(entry)
        self._write_history()

    def _write_history(self) -> None:
        try:
            os.makedirs(self.output_dir, exist_ok=True)
            path = os.path.join(self.output_dir, "history.json")
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(self.history, fh, ensure_ascii=False, indent=2, default=_json_default)
        except OSError:
            pass

    def save_result(self, result, label: str) -> str:
        """保存分析结果：DataFrame 保存为 CSV，dict 保存为 JSON。返回文件路径。"""
        results_dir = os.path.join(self.output_dir, "results")
        os.makedirs(results_dir, exist_ok=True)
        stamp = dt.datetime.now().strftime("%Y%m%d_%H%M%S_%f")
        safe_label = _SAFE_NAME.sub("_", label).strip("_") or "result"
        base = os.path.join(results_dir, f"{stamp}_{safe_label}")
        if isinstance(result, pd.DataFrame):
            path = base + ".csv"
            result.to_csv(path, index=False, encoding="utf-8-sig")
        elif isinstance(result, dict):
            path = base + ".json"
            with open(path, "w", encoding="utf-8") as fh:
                json.dump(result, fh, ensure_ascii=False, indent=2, default=_json_default)
        else:
            raise TypeError("仅支持保存表格数据或字典形式的结果。")
        self.record("保存结果", path)
        return os.path.abspath(path)

    def list_saved_results(self) -> list[str]:
        """列出已保存的结果文件。"""
        results_dir = os.path.join(self.output_dir, "results")
        if not os.path.isdir(results_dir):
            return []
        return sorted(os.path.join(results_dir, f) for f in os.listdir(results_dir))

    def load_result(self, path: str):
        """加载已保存的结果文件（csv 返回 DataFrame，json 返回 dict）。"""
        if not os.path.isfile(path):
            raise FileNotFoundError(f"文件不存在：{path}")
        ext = os.path.splitext(path)[1].lower()
        if ext == ".csv":
            return pd.read_csv(path, encoding="utf-8-sig")
        if ext == ".json":
            with open(path, "r", encoding="utf-8") as fh:
                return json.load(fh)
        raise ValueError("仅支持加载 .csv 或 .json 格式的结果文件。")
