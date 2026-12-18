"""Operation history records with JSON save/load."""

import json
from dataclasses import dataclass
from datetime import datetime

TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


@dataclass
class OperationHistory:
    operationType: str
    timestamp: datetime
    datasetName: str = ""
    summary: str = ""
    resultText: str = ""
    resultFile: str = ""

    def to_dict(self):
        return {
            "operationType": self.operationType,
            "timestamp": self.timestamp.strftime(TIME_FORMAT),
            "datasetName": self.datasetName,
            "summary": self.summary,
            "resultText": self.resultText,
            "resultFile": self.resultFile,
        }

    @classmethod
    def from_dict(cls, data):
        try:
            parsed = datetime.strptime(str(data.get("timestamp", "")), TIME_FORMAT)
        except ValueError:
            parsed = datetime.now()
        return cls(
            operationType=str(data.get("operationType", "")),
            timestamp=parsed,
            datasetName=str(data.get("datasetName", "")),
            summary=str(data.get("summary", "")),
            resultText=str(data.get("resultText", "")),
            resultFile=str(data.get("resultFile", "")),
        )


class HistoryStore:
    """In-memory history with JSON persistence."""

    def __init__(self):
        self.records = []

    def add(self, operation_type, dataset_name="", summary="", result_text="", result_file=""):
        record = OperationHistory(
            operationType=operation_type,
            timestamp=datetime.now(),
            datasetName=dataset_name,
            summary=summary,
            resultText=result_text,
            resultFile=result_file,
        )
        self.records.append(record)
        return record

    def save(self, file_path):
        data = [record.to_dict() for record in self.records]
        with open(file_path, "w", encoding="utf-8") as fh:
            json.dump(data, fh, ensure_ascii=False, indent=2)
        return len(data)

    def load(self, file_path):
        """Load records from a JSON file and append them. Returns the number loaded."""
        with open(file_path, "r", encoding="utf-8") as fh:
            data = json.load(fh)
        if not isinstance(data, list):
            raise ValueError("历史记录文件格式错误：内容必须是列表。")
        loaded = [OperationHistory.from_dict(item) for item in data if isinstance(item, dict)]
        self.records.extend(loaded)
        return len(loaded)
