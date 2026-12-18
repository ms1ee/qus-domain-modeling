"""Core data structures used across the application."""
from dataclasses import dataclass, field
from datetime import datetime
from typing import Optional

import pandas as pd


@dataclass
class Dataset:
    """A tabular dataset held in the current session."""
    name: str
    df: pd.DataFrame
    imported_at: datetime = field(default_factory=datetime.now)

    @property
    def row_count(self) -> int:
        return len(self.df)

    @property
    def column_count(self) -> int:
        return self.df.shape[1]


@dataclass
class TransformationConfig:
    """Configuration of a row/column transformation."""
    mode: str
    delimiter: str = ","
    connector: str = ""
    prefix: str = ""
    suffix: str = ""
    text_marking: str = "none"


@dataclass
class FormattingRule:
    """Formatting rules configured by the user and reusable during export."""
    decimal_places: Optional[int] = None
    percentage: bool = False
    scientific_notation: bool = False
    date_format: Optional[str] = None
    string_processing_mode: Optional[str] = None

    def is_empty(self) -> bool:
        return (
            self.decimal_places is None
            and not self.percentage
            and not self.scientific_notation
            and not self.date_format
            and not self.string_processing_mode
        )


@dataclass
class HistoryEntry:
    """One record of an executed operation."""
    operation_type: str
    timestamp: str
    parameters: str
    summary: str
    saved_path: Optional[str] = None
