"""Domain data classes shared across the application."""
from dataclasses import dataclass
from typing import Optional


@dataclass
class PreviewConfig:
    """Configuration of the data preview (number of rows shown)."""
    rowLimitN: int = 5


@dataclass
class TransformationConfig:
    """Configuration of row/column transformation."""
    mode: str = "row_to_column"
    delimiter: str = ","
    connector: str = ""
    prefix: str = ""
    suffix: str = ""
    textMarkingMode: str = "none"  # none / single / double


@dataclass
class FormattingRule:
    """Formatting rules applied to data (also during export)."""
    decimalPlaces: Optional[int] = None
    percentageFormat: bool = False
    scientificNotation: bool = False
    dateFormat: Optional[str] = None
    stringProcessingMode: Optional[str] = None

    def is_empty(self) -> bool:
        return (
            self.decimalPlaces is None
            and not self.percentageFormat
            and not self.scientificNotation
            and self.dateFormat is None
            and self.stringProcessingMode is None
        )


@dataclass
class HistoryRecord:
    """One recorded operation in the session history."""
    timestamp: str
    operationType: str
    parameters: str
    resultContent: str = ""
    savedPath: str = ""


@dataclass
class OutputFile:
    """An exported output file and its worksheet name."""
    fileName: str
    worksheetName: str
