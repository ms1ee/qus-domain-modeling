"""Session state, operation history records and formatting rules."""
import os
import uuid
from dataclasses import asdict, dataclass, field
from datetime import datetime


@dataclass
class FormattingRule:
    """A formatting rule that can be applied to a field during export."""
    ruleType: str                      # "enum" | "number" | "date" | "string"
    column: str
    decimalPlaces: int = 2
    numberFormat: str = ""             # "decimal" | "percent" | "scientific"
    dateFormat: str = ""               # "ISO8601"
    stringProcessingMode: str = ""     # upper / lower / trim / remove_spaces / filter_special
    mapping: dict = field(default_factory=dict)


@dataclass
class HistoryEntry:
    """A record of one operation, optionally carrying its result text."""
    timestamp: str
    operationType: str
    resultType: str = ""
    content: str = ""
    savedPath: str = ""

    def to_dict(self):
        return asdict(self)

    @classmethod
    def from_dict(cls, data):
        return cls(
            timestamp=str(data.get("timestamp", "")),
            operationType=str(data.get("operationType", "")),
            resultType=str(data.get("resultType", "")),
            content=str(data.get("content", "")),
            savedPath=str(data.get("savedPath", "")),
        )


class Session:
    """Holds all state of one interactive run."""

    def __init__(self, output_dir=None):
        self.session_id = uuid.uuid4().hex[:8]
        self.start_time = datetime.now()
        self.file_path = ""
        self.file_format = ""
        self.sheet_names = []          # all worksheet names of the file
        self.frames = {}               # selected worksheet name -> DataFrame
        self.active_sheet = ""         # worksheet currently operated on
        self.history = []              # operations of this session
        self.loaded_history = []       # entries loaded from a JSON file
        self.rules = []                # formatting rules used at export
        self.output_dir = output_dir or os.path.join(os.getcwd(), "output")

    @property
    def sheet_count(self):
        return len(self.sheet_names)

    def active_df(self):
        if not self.active_sheet:
            return None
        return self.frames.get(self.active_sheet)

    def set_active_df(self, df):
        self.frames[self.active_sheet] = df

    def record(self, operation_type, result_type="", content=""):
        entry = HistoryEntry(
            timestamp=datetime.now().isoformat(timespec="seconds"),
            operationType=operation_type,
            resultType=result_type,
            content=content,
        )
        self.history.append(entry)
        return entry
