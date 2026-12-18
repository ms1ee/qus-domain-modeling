"""Application state, operation history and result persistence."""

import datetime
import json
import os

import pandas as pd

DEFAULT_HISTORY_DIR = os.path.join("output", "history")


def to_jsonable(obj):
    """Recursively convert an object into JSON-serializable structures."""
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_jsonable(v) for v in obj]
    if obj is None or isinstance(obj, (bool, int, float, str)):
        return obj
    if hasattr(obj, "item"):
        try:
            return to_jsonable(obj.item())
        except (ValueError, TypeError):
            pass
    return str(obj)


def write_result(result, path):
    """Write a DataFrame (.csv/.xlsx) or dict (.json) result to disk."""
    folder = os.path.dirname(os.path.abspath(path))
    os.makedirs(folder, exist_ok=True)
    ext = os.path.splitext(path)[1].lower()
    if isinstance(result, pd.DataFrame):
        if ext == ".xlsx":
            result.to_excel(path, index=False)
        else:
            result.to_csv(path, index=False, encoding="utf-8-sig")
    elif isinstance(result, dict):
        with open(path, "w", encoding="utf-8") as handle:
            json.dump(to_jsonable(result), handle, ensure_ascii=False, indent=2)
    else:
        raise ValueError("不支持保存该类型的结果")
    return path


def load_result_file(path):
    """Load a previously saved result (.csv/.xlsx -> DataFrame, .json -> dict)."""
    if not os.path.isfile(path):
        raise FileNotFoundError(f"文件不存在：{path}")
    ext = os.path.splitext(path)[1].lower()
    if ext == ".csv":
        return pd.read_csv(path, encoding="utf-8-sig")
    if ext in (".xlsx", ".xls"):
        return pd.read_excel(path)
    if ext == ".json":
        with open(path, "r", encoding="utf-8") as handle:
            return json.load(handle)
    raise ValueError("仅支持 .csv、.xlsx 或 .json 格式的结果文件")


def _copy_result(result):
    if isinstance(result, pd.DataFrame):
        return result.copy()
    if isinstance(result, dict):
        return dict(result)
    return None


class AppState:
    """Holds the workbook, the current working data, formatting rules and history."""

    def __init__(self):
        self.file_path = None
        self.workbook = {}
        self.current_sheet = None
        self.df = None
        self.format_rules = []
        self.history = []

    def load_workbook(self, path, sheets):
        if not sheets:
            raise ValueError("没有可导入的工作表")
        self.file_path = path
        self.workbook = dict(sheets)
        first = next(iter(self.workbook))
        self.current_sheet = first
        self.df = self.workbook[first].copy()

    def switch_sheet(self, name):
        if name not in self.workbook:
            raise ValueError(f"工作表不存在：{name}")
        self.current_sheet = name
        self.df = self.workbook[name].copy()

    def replace_df(self, df, operation, summary):
        self.df = df
        self.add_history(operation, summary, df)

    def add_history(self, operation, summary, result=None):
        entry = {
            "序号": len(self.history) + 1,
            "时间": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "操作": operation,
            "摘要": summary,
            "结果": _copy_result(result),
        }
        self.history.append(entry)
        return entry

    def get_entry(self, index):
        if not 1 <= index <= len(self.history):
            raise ValueError("历史记录序号无效")
        return self.history[index - 1]

    def save_result(self, index, out_dir=DEFAULT_HISTORY_DIR):
        entry = self.get_entry(index)
        result = entry["结果"]
        if result is None:
            raise ValueError("该记录没有可保存的结果")
        ext = ".csv" if isinstance(result, pd.DataFrame) else ".json"
        stamp = datetime.datetime.now().strftime("%Y%m%d_%H%M%S")
        path = os.path.join(out_dir, f"history_{entry['序号']:03d}_{stamp}{ext}")
        return write_result(result, path)
