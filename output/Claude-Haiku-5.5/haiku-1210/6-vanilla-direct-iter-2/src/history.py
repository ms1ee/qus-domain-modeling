"""操作历史记录的管理、保存与加载。"""

import datetime as dt
import json

import pandas as pd


class HistoryManager:
    """保存每次操作的摘要及可选的结果数据。"""

    def __init__(self):
        self._records = []
        self._next_id = 1

    def __len__(self):
        return len(self._records)

    def _append(self, operation, summary, data, time_text=None):
        record = {
            "id": self._next_id,
            "time": time_text or dt.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": str(operation),
            "summary": "" if summary is None else str(summary),
            "data": data.copy() if isinstance(data, pd.DataFrame) else None,
        }
        self._next_id += 1
        self._records.append(record)
        return record["id"]

    def add(self, operation, summary, data=None):
        """新增一条历史记录，返回记录编号。"""
        return self._append(operation, summary, data)

    def records(self):
        """返回全部记录的副本列表。"""
        return list(self._records)

    def get(self, record_id):
        """按编号获取记录，不存在时抛出 KeyError。"""
        for record in self._records:
            if record["id"] == record_id:
                return record
        raise KeyError(f"历史记录编号不存在：{record_id}")

    def save(self, path, record_ids=None):
        """将指定记录（默认全部）保存为 JSON 文件。"""
        if record_ids is None:
            selected = list(self._records)
        else:
            selected = [self.get(rid) for rid in record_ids]
        payload = []
        for record in selected:
            data = record["data"]
            payload.append({
                "id": record["id"],
                "time": record["time"],
                "operation": record["operation"],
                "summary": record["summary"],
                "data": None if data is None else json.loads(
                    data.to_json(orient="split", date_format="iso", default_handler=str)
                ),
            })
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(payload, fh, ensure_ascii=False, indent=2)
        return path

    def load(self, path):
        """从 JSON 文件加载历史记录（追加到当前历史），返回加载条数。"""
        with open(path, "r", encoding="utf-8") as fh:
            payload = json.load(fh)
        if not isinstance(payload, list):
            raise ValueError("历史记录文件格式不正确。")
        count = 0
        for item in payload:
            data = None
            raw = item.get("data")
            if raw is not None:
                data = pd.DataFrame(raw.get("data", []), columns=raw.get("columns"))
            self._append(item.get("operation", "未知操作"), item.get("summary", ""), data,
                         time_text=item.get("time"))
            count += 1
        return count
