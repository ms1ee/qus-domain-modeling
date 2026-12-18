"""Session state, operation history recording, and persistence."""
import datetime as _dt
import json
import math

import numpy as np
import pandas as pd


def to_plain(obj):
    """Convert pandas/numpy objects into JSON-compatible plain Python structures."""
    if isinstance(obj, pd.DataFrame):
        return {
            "columns": [str(c) for c in obj.columns],
            "rows": [[to_plain(v) for v in row]
                     for row in obj.itertuples(index=False, name=None)],
        }
    if isinstance(obj, pd.Series):
        return {str(k): to_plain(v) for k, v in obj.items()}
    if isinstance(obj, dict):
        return {str(k): to_plain(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple, set)):
        return [to_plain(v) for v in obj]
    if obj is pd.NaT or obj is pd.NA or obj is None:
        return None
    if isinstance(obj, np.generic):
        obj = obj.item()
    if isinstance(obj, bool) or isinstance(obj, int) or isinstance(obj, str):
        return obj
    if isinstance(obj, float):
        return None if math.isnan(obj) else obj
    if isinstance(obj, (pd.Timestamp, _dt.date, _dt.datetime)):
        return obj.strftime("%Y-%m-%d %H:%M:%S") if hasattr(obj, "hour") else obj.strftime("%Y-%m-%d")
    return str(obj)


class Session:
    """Holds the imported workbook, the working dataset, export rules and history."""

    def __init__(self):
        self.workbook = {}
        self.current_sheet = None
        self.source_path = None
        self.df = None
        self.format_rules = []
        self.history = []

    def load_workbook(self, path, workbook):
        """Store imported worksheets and make the first one the working sheet."""
        self.workbook = dict(workbook)
        self.source_path = path
        first = next(iter(self.workbook))
        self.current_sheet = first
        self.df = self.workbook[first].copy()
        self.format_rules = []

    def switch_sheet(self, name):
        """Switch the working sheet, keeping modifications of the previous one."""
        if name not in self.workbook:
            raise KeyError(f"工作表不存在：{name}")
        if self.current_sheet is not None and self.df is not None:
            self.workbook[self.current_sheet] = self.df
        self.current_sheet = name
        self.df = self.workbook[name].copy()

    def record(self, operation, params=None, summary="", result=None):
        """Append an operation record to the history."""
        if isinstance(result, pd.DataFrame):
            kind = "dataframe"
        elif isinstance(result, dict):
            kind = "dict"
        elif result is None:
            kind = None
        else:
            kind = "value"
        entry = {
            "time": _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "params": to_plain(params or {}),
            "summary": summary,
            "result_kind": kind,
            "result": to_plain(result) if result is not None else None,
            "loaded": False,
        }
        self.history.append(entry)
        return entry


def format_history(records):
    """Return a numbered text listing of history records."""
    if not records:
        return "暂无操作历史记录。"
    lines = []
    for i, rec in enumerate(records, 1):
        flag = "（加载）" if rec.get("loaded") else ""
        lines.append(f"{i:>3}. [{rec.get('time', '')}] {rec.get('operation', '')}"
                     f"{flag} - {rec.get('summary', '')}")
    return "\n".join(lines)


def format_record_detail(record):
    """Return detailed text for one history record, including its saved result."""
    lines = [
        f"时间：{record.get('time', '')}",
        f"操作：{record.get('operation', '')}",
        f"参数：{json.dumps(record.get('params', {}), ensure_ascii=False, default=str)}",
        f"摘要：{record.get('summary', '')}",
    ]
    result = record.get("result")
    if result is None:
        lines.append("（该记录无结果数据）")
    elif record.get("result_kind") == "dataframe":
        df = pd.DataFrame(result["rows"], columns=result["columns"])
        lines.append(f"结果（共 {len(df)} 行）：")
        lines.append(df.head(20).to_string(index=False))
        if len(df) > 20:
            lines.append("（仅显示前 20 行）")
    else:
        text = json.dumps(result, ensure_ascii=False, indent=2, default=str)
        lines.append("结果：")
        lines.append(text[:3000] + ("\n...（内容过长已截断）" if len(text) > 3000 else ""))
    return "\n".join(lines)


def save_history(records, path):
    """Save history records (including results) to a JSON file."""
    payload = {
        "saved_at": _dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "records": records,
    }
    with open(path, "w", encoding="utf-8") as fh:
        json.dump(payload, fh, ensure_ascii=False, indent=2, default=str)


def load_history(path):
    """Load history records from a JSON file. Loaded records are flagged."""
    with open(path, "r", encoding="utf-8") as fh:
        payload = json.load(fh)
    records = payload.get("records") if isinstance(payload, dict) else None
    if not isinstance(records, list):
        raise ValueError("历史记录文件格式不正确")
    for rec in records:
        rec["loaded"] = True
    return records
