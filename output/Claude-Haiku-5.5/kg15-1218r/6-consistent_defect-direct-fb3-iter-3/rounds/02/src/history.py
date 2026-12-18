"""Operation history records with result saving and loading."""
import json
import os
from datetime import datetime

import pandas as pd


class HistoryManager:
    def __init__(self):
        self.records = []
        self._results = {}

    def add(self, operation, summary, result=None):
        """Add an operation record; `result` is an optional DataFrame. Returns record id."""
        rid = len(self.records) + 1
        record = {
            "id": rid,
            "time": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "summary": str(summary),
            "has_result": result is not None,
            "file": None,
        }
        self.records.append(record)
        if result is not None:
            if not isinstance(result, pd.DataFrame):
                result = pd.DataFrame(result)
            self._results[rid] = result.copy()
        return rid

    def get_result(self, rid):
        if rid < 1 or rid > len(self.records):
            raise KeyError(f"记录编号不存在：{rid}")
        return self._results.get(rid)

    def summary_text(self):
        if not self.records:
            return "暂无历史记录。"
        lines = []
        for rec in self.records:
            flag = "有结果" if rec["has_result"] else "无结果"
            lines.append(f"[{rec['id']}] {rec['time']}  {rec['operation']}  ({flag})  {rec['summary']}")
        return "\n".join(lines)

    def save(self, directory):
        """Save history.json and each result as CSV into directory."""
        os.makedirs(directory, exist_ok=True)
        for rec in self.records:
            rid = rec["id"]
            if rec["has_result"] and rid in self._results:
                fname = f"result_{rid}.csv"
                self._results[rid].to_csv(os.path.join(directory, fname),
                                          index=False, encoding="utf-8-sig")
                rec["file"] = fname
            else:
                rec["file"] = None
        path = os.path.join(directory, "history.json")
        with open(path, "w", encoding="utf-8") as f:
            json.dump(self.records, f, ensure_ascii=False, indent=2)
        return path

    def load(self, directory):
        """Load history records and results from directory. Returns the number loaded."""
        path = os.path.join(directory, "history.json")
        if not os.path.isfile(path):
            raise FileNotFoundError(f"未找到历史记录文件：{path}")
        with open(path, "r", encoding="utf-8") as f:
            data = json.load(f)
        count = 0
        for rec in data:
            new_id = len(self.records) + 1
            new = dict(rec)
            new["id"] = new_id
            fname = rec.get("file")
            fpath = os.path.join(directory, fname) if fname else None
            if fpath and os.path.isfile(fpath):
                self._results[new_id] = pd.read_csv(fpath, encoding="utf-8-sig")
                new["has_result"] = True
                new["file"] = fname
            else:
                new["has_result"] = False
                new["file"] = None
            self.records.append(new)
            count += 1
        return count
