"""操作历史记录管理：记录、查看、保存与加载历史结果。"""

import datetime
import json
import os

import pandas as pd

INDEX_FILE = "history_index.json"
_EXTENSIONS = {"table": ".csv", "json": ".json", "text": ".txt"}


class HistoryManager:
    def __init__(self):
        self._records = []
        self._next_id = 1

    def __len__(self):
        return len(self._records)

    @staticmethod
    def _kind(data):
        if isinstance(data, pd.DataFrame):
            return "table"
        if isinstance(data, dict):
            return "json"
        return "text"

    def add(self, operation, summary, data):
        """记录一次操作结果，data 可为 DataFrame、dict 或文本。返回记录编号。"""
        if not isinstance(data, (pd.DataFrame, dict, str)):
            data = str(data)
        record = {
            "id": self._next_id,
            "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "summary": summary,
            "data": data,
        }
        self._records.append(record)
        self._next_id += 1
        return record["id"]

    def records(self):
        return list(self._records)

    def _find(self, record_id):
        for record in self._records:
            if record["id"] == record_id:
                return record
        raise ValueError(f"未找到编号为 {record_id} 的历史记录。")

    def format_list(self):
        if not self._records:
            return "暂无历史记录。"
        lines = [f"{'编号':<6}{'时间':<22}{'操作':<16}摘要"]
        for record in self._records:
            lines.append(f"{record['id']:<6}{record['time']:<22}{record['operation']:<16}{record['summary']}")
        return "\n".join(lines)

    def format_record(self, record_id, max_rows=50):
        record = self._find(record_id)
        data = record["data"]
        header = f"[{record['id']}] {record['time']}  {record['operation']}\n摘要: {record['summary']}"
        if isinstance(data, pd.DataFrame):
            body = data.head(max_rows).to_string(index=False)
            if len(data) > max_rows:
                body += f"\n（共 {len(data)} 行，仅显示前 {max_rows} 行）"
        elif isinstance(data, dict):
            body = json.dumps(data, ensure_ascii=False, indent=2, default=str)
        else:
            body = str(data)
        return f"{header}\n{body}"

    def save(self, directory):
        """将全部历史结果保存到目录：表格存为 CSV，统计结果存为 JSON，文本存为 TXT。"""
        if not self._records:
            raise ValueError("没有可保存的历史记录。")
        os.makedirs(directory, exist_ok=True)
        index = []
        for record in self._records:
            data = record["data"]
            kind = self._kind(data)
            filename = f"result_{record['id']}{_EXTENSIONS[kind]}"
            path = os.path.join(directory, filename)
            if kind == "table":
                data.to_csv(path, index=False, encoding="utf-8-sig")
            elif kind == "json":
                with open(path, "w", encoding="utf-8") as handle:
                    json.dump(data, handle, ensure_ascii=False, indent=2, default=str)
            else:
                with open(path, "w", encoding="utf-8") as handle:
                    handle.write(data)
            index.append({
                "id": record["id"],
                "time": record["time"],
                "operation": record["operation"],
                "summary": record["summary"],
                "kind": kind,
                "file": filename,
            })
        index_path = os.path.join(directory, INDEX_FILE)
        with open(index_path, "w", encoding="utf-8") as handle:
            json.dump({"records": index}, handle, ensure_ascii=False, indent=2)
        return len(index)

    def load(self, directory):
        """从目录加载历史结果，追加到当前历史中（重新分配编号）。返回加载条数。"""
        index_path = os.path.join(directory, INDEX_FILE)
        if not os.path.isfile(index_path):
            raise ValueError("指定目录中没有历史记录索引文件。")
        with open(index_path, "r", encoding="utf-8") as handle:
            payload = json.load(handle)
        loaded = 0
        for item in payload.get("records", []):
            path = os.path.join(directory, item["file"])
            if not os.path.isfile(path):
                raise ValueError(f"缺少历史结果文件: {item['file']}")
            kind = item["kind"]
            if kind == "table":
                data = pd.read_csv(path, encoding="utf-8-sig")
            elif kind == "json":
                with open(path, "r", encoding="utf-8") as handle:
                    data = json.load(handle)
            else:
                with open(path, "r", encoding="utf-8") as handle:
                    data = handle.read()
            self._records.append({
                "id": self._next_id,
                "time": item.get("time", ""),
                "operation": item.get("operation", ""),
                "summary": item.get("summary", ""),
                "data": data,
            })
            self._next_id += 1
            loaded += 1
        return loaded
