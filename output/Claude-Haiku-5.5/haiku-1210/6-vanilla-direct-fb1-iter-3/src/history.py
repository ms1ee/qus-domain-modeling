"""操作历史记录：记录、保存、加载与查看。"""
import datetime
import json
import os

import pandas as pd


def to_jsonable(obj):
    """将结果对象转换为可 JSON 序列化的结构。"""
    if isinstance(obj, dict):
        return {str(k): to_jsonable(v) for k, v in obj.items()}
    if isinstance(obj, (list, tuple)):
        return [to_jsonable(v) for v in obj]
    if isinstance(obj, pd.DataFrame):
        return obj.to_dict(orient="records")
    if obj is None or isinstance(obj, (bool, int, float, str)):
        return obj
    if hasattr(obj, "item"):
        try:
            return obj.item()
        except (ValueError, TypeError):
            pass
    return str(obj)


class HistoryManager:
    """管理操作历史记录。"""

    def __init__(self):
        self.entries = []

    def add(self, module: str, operation: str, summary: str, result=None) -> int:
        entry = {
            "时间": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "模块": module,
            "操作": operation,
            "摘要": summary,
            "结果": result,
            "来源": "本次会话",
        }
        self.entries.append(entry)
        return len(self.entries) - 1

    def save(self, path: str) -> str:
        directory = os.path.dirname(os.path.abspath(path))
        os.makedirs(directory, exist_ok=True)
        base = os.path.splitext(os.path.basename(path))[0]
        records = []
        for i, entry in enumerate(self.entries, 1):
            rec = {k: v for k, v in entry.items() if k not in ("结果", "来源")}
            result = entry.get("结果")
            if isinstance(result, pd.DataFrame):
                fname = f"{base}_result_{i}.csv"
                result.to_csv(os.path.join(directory, fname), index=False, encoding="utf-8-sig")
                rec["结果文件"] = fname
            elif result is not None:
                rec["结果"] = to_jsonable(result)
            records.append(rec)
        with open(path, "w", encoding="utf-8") as f:
            json.dump({"records": records}, f, ensure_ascii=False, indent=2)
        return path

    def load(self, path: str) -> int:
        if not os.path.isfile(path):
            raise FileNotFoundError(f"历史记录文件不存在：{path}")
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        records = data.get("records") if isinstance(data, dict) else data
        if not isinstance(records, list):
            raise ValueError("历史记录文件格式不正确")
        directory = os.path.dirname(os.path.abspath(path))
        count = 0
        for rec in records:
            if not isinstance(rec, dict):
                continue
            entry = {
                "时间": rec.get("时间", ""),
                "模块": rec.get("模块", ""),
                "操作": rec.get("操作", ""),
                "摘要": rec.get("摘要", ""),
                "结果": rec.get("结果"),
                "来源": "加载文件",
            }
            fname = rec.get("结果文件")
            if fname:
                fpath = os.path.join(directory, fname)
                if os.path.isfile(fpath):
                    entry["结果"] = pd.read_csv(fpath, encoding="utf-8-sig")
            self.entries.append(entry)
            count += 1
        return count
