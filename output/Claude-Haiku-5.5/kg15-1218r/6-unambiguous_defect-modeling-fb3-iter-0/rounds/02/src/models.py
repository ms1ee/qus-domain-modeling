"""Data classes representing the main domain concepts of the tool."""
from dataclasses import dataclass
from typing import Optional


@dataclass
class DataFile:
    filePath: str
    fileName: str
    fileFormat: str
    sheetCount: int


@dataclass
class Worksheet:
    name: str
    index: int
    rowCount: int
    columnCount: int


@dataclass
class Field:
    name: str
    dataType: str
    missingRate: float


@dataclass
class DelimiterConfig:
    delimiter: str = ","
    connector: str = ""
    prefix: str = ""
    suffix: str = ""


@dataclass
class TextQualifier:
    mode: str = "none"


@dataclass
class FormattingRule:
    decimalPlaces: int = 2
    numberFormat: str = "fixed"
    dateFormat: str = "iso"
    stringProcessingMode: str = "none"
    mappingFilePath: Optional[str] = None


@dataclass
class HistoryEntry:
    entryId: str
    operationType: str
    timestamp: str
    description: str
    resultFile: Optional[str] = None
