"""Input parsing, station resolution and query execution."""

import difflib
import re
from dataclasses import dataclass, field

from pathfinding import ShortestPath, PathfindingConfig  # noqa: F401 (re-exported for callers)
from fare_calculator import Sum_money, calculate_estimated_time

INPUT_FORMAT_HINT = "Input format incorrect, please use 'Starting Station; Ending Station' format"
_SEPARATOR_RE = re.compile(r"[;,\uff1b\uff0c]")   # ; , and full-width variants
_NAME_NOISE_RE = re.compile(r"[\s\-_\u00b7]+")    # spaces, hyphens, underscores, middle dots
FUZZY_CUTOFF = 0.6


class QueryError(Exception):
    """Base class for user-facing query errors."""


class InputFormatError(QueryError):
    """The query text does not follow the 'Start; End' format."""


class StationNotFoundError(QueryError):
    """A station name could not be matched to any station."""


class LogicalQueryError(QueryError):
    """The query is logically invalid, e.g. same start and end stations."""


class NoPathFoundError(QueryError):
    """No route exists between the two stations under the given constraints."""


@dataclass
class QueryResult:
    """All information produced by one successful query."""

    start: str
    end: str
    mode: str
    max_transfers: object
    line_preference: list
    stations: list                 # station names in travel order (start -> end)
    edges: list                    # Edge objects along the path
    distance_m: int
    fare: int
    transfer_count: int
    transfer_stations: list        # dicts: station, from_line, to_line
    lines: list                    # involved line names in order of appearance
    estimated_time: float
    notes: list = field(default_factory=list)


def parse_query(text):
    """Split 'Starting Station; Ending Station' into two raw names."""
    if text is None or not text.strip():
        raise InputFormatError(INPUT_FORMAT_HINT)
    parts = _SEPARATOR_RE.split(text)
    if len(parts) != 2:
        raise InputFormatError(INPUT_FORMAT_HINT)
    start, end = parts[0].strip(), parts[1].strip()
    if not start or not end:
        raise InputFormatError(INPUT_FORMAT_HINT)
    return start, end


def normalize_name(name):
    """Normalize a station name for loose matching."""
    text = name.strip().lower()
    text = _NAME_NOISE_RE.sub("", text)
    for suffix in ("station", "\u7ad9"):   # 'station' and the Chinese word for station
        if text.endswith(suffix) and len(text) > len(suffix):
            text = text[:-len(suffix)]
    return text


class QueryService:
    """Resolves station names and runs shortest-path fare queries on a network."""

    def __init__(self, network):
        self.network = network
        self._norm_map = {}
        for name in network.station_to_number:
            self._norm_map.setdefault(normalize_name(name), name)

    def resolve_station(self, raw, role):
        """Resolve a user-supplied station name.

        Returns (official_name, note). note is None for exact/normalized matches,
        or a message describing the nearest-station match.
        role is 'starting' or 'ending' and is used in messages.
        """
        if raw in self.network.station_to_number:
            return raw, None
        key = normalize_name(raw)
        if key in self._norm_map:
            return self._norm_map[key], None
        matches = difflib.get_close_matches(key, list(self._norm_map), n=1, cutoff=FUZZY_CUTOFF)
        if matches:
            name = self._norm_map[matches[0]]
            note = f"{role.capitalize()} station '{raw}' matched to nearest station '{name}'"
            return name, note
        raise StationNotFoundError(
            f"{role.capitalize()} station '{raw}' does not exist, please check the station name")

    def query(self, text, config=None):
        """Run a full query from raw input text and return a QueryResult."""
        config = config if config is not None else PathfindingConfig()
        start_raw, end_raw = parse_query(text)
        start, start_note = self.resolve_station(start_raw, "starting")
        end, end_note = self.resolve_station(end_raw, "ending")
        if start == end:
            raise LogicalQueryError("Starting station cannot be the same as the ending station")

        notes = [n for n in (start_note, end_note) if n]
        for line in config.preferred_lines:
            if line not in self.network.lines:
                notes.append(f"Line '{line}' is not in the network data; preference has no effect")

        src = self.network.number_of(start)
        dst = self.network.number_of(end)

        try:
            sp = ShortestPath(self.network.graph, src, config)
        except Exception as exc:
            raise QueryError(f"Path calculation failed: {exc}") from exc
        if not sp.has_path_to(dst):
            raise NoPathFoundError(
                f"No route found from '{start}' to '{end}' "
                f"(mode: {config.mode}, max transfers: {config.max_transfers})")

        try:
            numbers, edges = sp.path_with_edges(dst)
            distance = sp.dist_to[dst]
            transfers = sp.get_transfer_count(dst)
        except Exception as exc:
            raise QueryError(f"Path calculation failed: {exc}") from exc

        try:
            fare = Sum_money(distance)
            est_time = calculate_estimated_time(distance, transfers)
        except Exception as exc:
            raise QueryError(f"Fare calculation failed: {exc}") from exc

        names = [self.network.name_of(n) for n in numbers]
        transfer_stations = []
        for i in range(1, len(edges)):
            if edges[i - 1].line != edges[i].line:
                transfer_stations.append({
                    "station": names[i],
                    "from_line": edges[i - 1].line,
                    "to_line": edges[i].line,
                })
        lines = []
        for edge in edges:
            if edge.line not in lines:
                lines.append(edge.line)

        return QueryResult(
            start=start,
            end=end,
            mode=config.mode,
            max_transfers=config.max_transfers,
            line_preference=list(config.preferred_lines),
            stations=names,
            edges=edges,
            distance_m=distance,
            fare=fare,
            transfer_count=transfers,
            transfer_stations=transfer_stations,
            lines=lines,
            estimated_time=est_time,
            notes=notes,
        )
