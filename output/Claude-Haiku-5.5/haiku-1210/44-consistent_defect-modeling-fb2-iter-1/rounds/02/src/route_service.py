"""Query service: station name standardisation, route computation and fare."""

import difflib
import re
from datetime import datetime

try:
    from fare_calculator import Sum_money, calculate_estimated_time
    from pathfinding import PathfindingConfig, ShortestPath  # noqa: F401
except ImportError:  # imported as part of the 'src' package
    from src.fare_calculator import Sum_money, calculate_estimated_time
    from src.pathfinding import PathfindingConfig, ShortestPath  # noqa: F401

FUZZY_MATCH_CUTOFF = 0.6


class StationNotFoundError(Exception):
    """Raised when a station name cannot be resolved."""


class QueryError(Exception):
    """Raised for logically invalid queries or path calculation failures."""


def normalize_name(name):
    """Normalise a station name for comparison (case, spacing, punctuation, suffix)."""
    text = name.strip().lower()
    text = re.sub(r"[\s\-_'.]", "", text)
    if text.endswith("station"):
        text = text[: -len("station")]
    if text.endswith("站"):
        text = text[:-1]
    return text


def resolve_station(graph, raw_name):
    """Map user input to an official station name.

    Returns:
        (official_name, changed) where ``changed`` is True when the input had
        to be standardised or matched to a nearby station.

    Raises:
        StationNotFoundError: if no station is sufficiently similar.
    """
    raw = (raw_name or "").strip()
    if not raw:
        raise StationNotFoundError(raw_name)
    if graph.has_station(raw):
        return raw, False

    index = {}
    for name in graph.station_names():
        index.setdefault(normalize_name(name), name)

    key = normalize_name(raw)
    if key in index:
        return index[key], True

    close = difflib.get_close_matches(key, list(index), n=1, cutoff=FUZZY_MATCH_CUTOFF)
    if close:
        return index[close[0]], True

    raise StationNotFoundError(raw)


class QueryResult:
    """Outcome of a single route query."""

    def __init__(self, start, end, config, timestamp=None):
        self.start = start
        self.end = end
        self.mode = config.mode
        self.max_transfers = config.max_transfers
        self.preferred_lines = list(config.preferred_lines)
        self.timestamp = timestamp or datetime.now().isoformat(timespec="seconds")
        self.found = False
        self.station_path = []   # station names, displayed end -> start
        self.edges = []          # Edge objects in start -> end order
        self.segments = []       # per-line segments, ordered start -> end
        self.transfers = []      # transfer details, ordered start -> end
        self.lines = []          # involved lines in order of appearance
        self.distance_m = 0.0
        self.transfer_count = 0
        self.fare = None
        self.fare_error = None
        self.estimated_minutes = 0.0


def _build_segments(graph, edges_start_to_end):
    """Group the path into line segments (start -> end) and list transfers."""
    segments = []
    for edge in edges_start_to_end:
        src = graph.name_of(edge.source)
        dst = graph.name_of(edge.dest)
        if segments and segments[-1]["line"] == edge.line:
            seg = segments[-1]
            seg["to"] = dst
            seg["distance_m"] += edge.distance
            seg["stop_count"] += 1
        else:
            segments.append({"line": edge.line, "from": src, "to": dst,
                             "distance_m": edge.distance, "stop_count": 1})

    transfers = []
    for i in range(len(segments) - 1):
        transfers.append({
            "station": segments[i]["to"],
            "from_line": segments[i]["line"],
            "to_line": segments[i + 1]["line"],
        })
    return segments, transfers


def run_query(graph, start_name, end_name, config):
    """Compute the optimal route and fare between two stations.

    Raises:
        QueryError: for logical errors or path calculation failures.
    """
    if start_name == end_name:
        raise QueryError("Starting station cannot be the same as the ending station")

    src = graph.number_of(start_name)
    dst = graph.number_of(end_name)
    result = QueryResult(start_name, end_name, config)

    try:
        sp = ShortestPath(graph, src, config)
        found = sp.has_path_to(dst)
        if not found:
            return result
        numbers, edges = sp.path_with_edges(dst)
        distance = float(sp.dist_to[dst])
        transfers = sp.get_transfer_count(dst)
    except Exception as exc:  # defensive: surface any algorithm failure cleanly
        raise QueryError(f"Path calculation failed: {exc}") from exc

    result.found = True
    # Path is computed start -> end; the display sequence is end -> start.
    result.station_path = [graph.name_of(n) for n in reversed(numbers)]
    result.edges = edges
    result.distance_m = distance
    result.transfer_count = transfers
    result.segments, result.transfers = _build_segments(graph, edges)

    lines = []
    for seg in result.segments:
        if seg["line"] not in lines:
            lines.append(seg["line"])
    result.lines = lines

    try:
        result.estimated_minutes = calculate_estimated_time(distance, transfers)
    except (TypeError, ValueError) as exc:
        raise QueryError(f"Time estimation failed: {exc}") from exc

    try:
        result.fare = Sum_money(distance)
    except (TypeError, ValueError) as exc:
        result.fare = None
        result.fare_error = str(exc)

    return result
