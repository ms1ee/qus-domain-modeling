"""Operation history management: recording, viewing, saving and loading."""

import datetime
import os
import pickle


class History:
    """Keeps a list of operation records; each record holds an optional result."""

    def __init__(self):
        self._records = []

    def __len__(self):
        return len(self._records)

    @property
    def records(self):
        return list(self._records)

    def add(self, operation, summary, result=None):
        self._records.append({
            "time": datetime.datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
            "operation": operation,
            "summary": summary,
            "result": result,
        })

    def describe_lines(self):
        lines = []
        for index, record in enumerate(self._records, 1):
            lines.append(
                f"{index}. [{record['time']}] {record['operation']} - {record['summary']}"
            )
        return lines

    def save(self, path):
        directory = os.path.dirname(os.path.abspath(path))
        if not os.path.isdir(directory):
            raise ValueError("保存目录不存在")
        try:
            with open(path, "wb") as handle:
                pickle.dump(self._records, handle)
        except Exception as exc:
            raise ValueError(f"保存历史记录失败: {exc}") from exc
        return path

    def load(self, path):
        if not path or not os.path.isfile(path):
            raise ValueError("历史文件不存在")
        try:
            with open(path, "rb") as handle:
                data = pickle.load(handle)
        except Exception as exc:
            raise ValueError("历史文件无法读取或格式不正确") from exc
        if not isinstance(data, list) or not all(isinstance(r, dict) for r in data):
            raise ValueError("历史文件格式不正确")
        self._records = data
        return len(self._records)
