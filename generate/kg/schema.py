"""Shared contracts. No model calls or benchmark access at import time."""
from dataclasses import asdict, dataclass, field
import hashlib

POLICY = 'kg-prd-repair-v19'
RELATION_POLICIES = ('kg-prd-repair-v16', 'kg-prd-repair-v17', 'kg-prd-repair-v18', POLICY)
READABLE_POLICIES = frozenset(f'kg-prd-repair-v{n}' for n in range(1, 19)) | {POLICY}
SCHEMA_VERSION = 1
NORMAL_STOPS = ('passed', 'repair_limit', 'response_retry_limit', 'no_supported_prd_repair')


class EvidenceError(ValueError):
    """A proposed link or edit lacks valid allowed evidence."""


class ResponseLimitError(RuntimeError):
    def __init__(self, stage, reason='structured response retries exhausted'):
        super().__init__(reason)
        self.stage = stage


def digest(text):
    return hashlib.sha256(text.encode('utf-8')).hexdigest()


@dataclass
class SourceRegistry:
    sources: dict

    def to_dict(self):
        return asdict(self)


@dataclass
class PRDDocument:
    revision_id: int
    text: str
    sha256: str
    items: dict

    def to_dict(self):
        return asdict(self)


@dataclass
class Structure:
    symbols: dict
    calls: list
    metrics: dict
    unresolved: list
    source_hash: str

    def model_projection(self):
        return {'symbols': self.symbols, 'calls': self.calls}


@dataclass
class GraphSnapshot:
    graph: object
    prd_hash: str
    source_hash: str
    revision_id: int
    unresolved: list = field(default_factory=list)
    review: dict = field(default_factory=dict)


@dataclass
class Diagnostic:
    rows: dict
    selected: list
    conflict_partners: list
    observations: dict
    paths: list
    cutoff_ties: list
    prd_hash: str
    source_hash: str
    included_ties: list = field(default_factory=list)
    selection_policy: str = 'include-cutoff-ties-v1'
    conflict_evidence: list = field(default_factory=list)
    mapping_evidence: list = field(default_factory=list)
    withheld_targets: dict = field(default_factory=dict)

    def to_dict(self):
        return asdict(self)


@dataclass
class EditDecision:
    accepted: bool
    reason: str
    document: PRDDocument | None = None
    edits: list = field(default_factory=list)
    status: str = 'no_supported_prd_repair'


def validate_scope(value, feedback_level):
    if feedback_level != 3:
        if value is not None:
            raise ValueError('--regeneration-scope is valid only for feedback level 3')
        return None
    if value is None:
        return 'full'
    if value not in ('full','affected'):
        raise ValueError('--regeneration-scope must be full or affected')
    return value


def validate_top_k(value, feedback_level):
    if feedback_level != 3:
        if value is not None:
            raise ValueError('--kg-top-k is valid only for feedback level 3')
        return None
    value = 3 if value is None else value
    if type(value) is not int or not 1 <= value <= 10:
        raise ValueError('kg_top_k must be an integer between 1 and 10')
    return value
