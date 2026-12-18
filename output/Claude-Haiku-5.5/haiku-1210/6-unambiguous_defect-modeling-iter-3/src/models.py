"""领域模型：与领域模型对应的轻量数据结构。"""
from dataclasses import dataclass
from datetime import datetime

SUPPORTED_EXTENSIONS = (".xlsx", ".xls")


@dataclass
class DataFile:
    filePath: str
    fileName: str
    format: str
    worksheetCount: int


@dataclass
class Worksheet:
    name: str
    index: int
    rowCount: int
    columnCount: int


@dataclass
class FieldMetadata:
    name: str
    dataType: str      # numerical / categorical / date
    missingRate: float


@dataclass
class HistoryEntry:
    timestamp: datetime
    operationType: str
    resultSnapshot: str
    dataPath: str = ""
