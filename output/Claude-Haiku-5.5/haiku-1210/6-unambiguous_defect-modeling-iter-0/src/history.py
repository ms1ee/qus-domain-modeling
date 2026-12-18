"""Operation history: recording, saving, loading."""
import json
from dataclasses import asdict, dataclass
from datetime import datetime
from typing import List

import pandas as pd

MAX_PAYLOAD_ROWS = 200


@dataclass
class HistoryRecord:
    timestamp: str
    name: str
    result_payload: str


class OperationHistory:
    def __init__(self):
        self.records: List[HistoryRecord] = []

    def __len__(self):
        return len(self.records)

    def add(self, name: str, payload) -> HistoryRecord:
        """Record an operation. DataFrame payloads are stored as CSV text (first rows only)."""
        if isinstance(payload, pd.DataFrame):
            text = payload.head(MAX_PAYLOAD_ROWS).to_csv(index=False)
        else:
            text = str(payload)
        record = HistoryRecord(datetime.now().isoformat(timespec="seconds"), name, text)
        self.records.append(record)
        return record

    def save(self, path: str) -> None:
        data = {"records": [asdict(r) for r in self.records]}
        with open(path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)

    def load(self, path: str) -> int:
        """Load records from a JSON file (appended to current history). Returns number loaded."""
        with open(path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, dict) or not isinstance(data.get("records"), list):
            raise ValueError("历史文件格式不正确。")
        loaded = []
        for item in data["records"]:
            try:
                loaded.append(HistoryRecord(str(item["timestamp"]), str(item["name"]),
                                            str(item["result_payload"])))
            except (KeyError, TypeError) as exc:
                raise ValueError("历史文件记录缺少必要字段。") from exc
        self.records.extend(loaded)
        return len(loaded)
