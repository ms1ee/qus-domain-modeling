"""Query service: input parsing, station name resolution and route computation."""

import difflib
import re
import unicodedata
from dataclasses import dataclass, field
from typing import List, Optional, Tuple

from data_loader import DATA_FILE_PATH, build_graph, load_subway_data
from models import Graph, Query, Route, RouteSegment, Transfer
from pathfinding import (
    MODE_SHORTEST_DISTANCE,
    VALID_MODES,
    PathfindingConfig,
    PathNotFoundError,
    ShortestPath,
)
from route_report import build_summary
from models import PathSummary

SEPARATOR_PATTERN = re.compile(r"[;；,，]")
FUZZY_MATCH_CUTOFF = 0.6


class QueryError(Exception):
    """Base class for user-facing query errors."""


class InputFormatError(QueryError):
    """The query text does not follow the 'Starting Station; Ending Station' format."""


class StationNotFoundError(QueryError):
    """A station name could not be matched to any station."""


class LogicValidationError(QueryError):
    """A logically invalid query, e.g. identical start and end stations."""


class NoRouteError(QueryError):
    """No path satisfies the constraints."""


@dataclass
class QueryResult:
    """Everything produced by one successful query."""

    query: Query
    route: Route
    summary: PathSummary
    notes: List[str] = field(default_factory=list)


def normalize_name(name: str) -> str:
    """Normalize a station name for comparison (case, width, spaces, trailing '站')."""
    text = unicodedata.normalize("NFKC", name).strip().lower()
    text = re.sub(r"\s+", "", text)
    if text.endswith("站") and len(text) > 1:
        text = text[:-1]
    return text


def parse_query_input(text: str) -> Tuple[str, str]:
    """Split 'Starting Station; Ending Station' into two raw names."""
    parts = [part.strip() for part in SEPARATOR_PATTERN.split(text)]
    if len(parts) != 2 or not all(parts):
        raise InputFormatError(
            "Input format incorrect, please use 'Starting Station; Ending Station' format"
        )
    return parts[0], parts[1]


def parse_line_preference(value: Optional[str]) -> List[str]:
    """Split a comma-separated line preference string into line names."""
    if not value:
        return []
    return [part.strip() for part in re.split(r"[,，;；]", value) if part.strip()]


def build_route(graph: Graph, nodes: List[int], edges) -> Route:
    """Convert station numbers and edges into a Route with segments and transfers."""
    names = [graph.name_of(number) for number in nodes]
    segments = [
        RouteSegment(names[i], names[i + 1], edges[i].distance, edges[i].line)
        for i in range(len(edges))
    ]
    transfers: List[Transfer] = []
    for i in range(len(edges) - 1):
        if edges[i].line != edges[i + 1].line:
            station = names[i + 1]
            involved = [edges[i].line, edges[i + 1].line]
            for line in graph.get_station_lines(station):
                if line not in involved:
                    involved.append(line)
            transfers.append(Transfer(station=station, line_names=involved))
    total = float(sum(edge.distance for edge in edges))
    return Route(
        station_sequence=names,
        segments=segments,
        transfers=transfers,
        total_distance_meters=total,
    )


class SubwayService:
    """Loads the network once and answers fare/route queries."""

    def __init__(self, data_path: str = DATA_FILE_PATH) -> None:
        self.data_path = data_path
        self.data = load_subway_data(data_path)
        self.graph = build_graph(self.data)
        self._normalized_stations = {}
        for name in self.graph.station_names():
            self._normalized_stations.setdefault(normalize_name(name), name)
        self._normalized_lines = {}
        for line in self.graph.all_lines():
            self._normalized_lines.setdefault(normalize_name(line), line)

    def resolve_station(self, raw: str, role: str) -> Tuple[str, Optional[str]]:
        """Resolve a raw station name to an official name.

        Returns (official_name, note). The note is set when a fuzzy match was used.
        """
        if not raw or not raw.strip():
            raise InputFormatError(
                "Input format incorrect, please use 'Starting Station; Ending Station' format"
            )
        key = normalize_name(raw)
        if key in self._normalized_stations:
            return self._normalized_stations[key], None
        matches = difflib.get_close_matches(
            key, list(self._normalized_stations.keys()), n=1, cutoff=FUZZY_MATCH_CUTOFF
        )
        if matches:
            official = self._normalized_stations[matches[0]]
            note = f"{role} station '{raw}' matched to nearest station '{official}'"
            return official, note
        raise StationNotFoundError(
            f"{role} station '{raw}' does not exist, please check the station name"
        )

    def resolve_lines(self, preferences: List[str]) -> Tuple[List[str], List[str]]:
        """Map preference strings to official line names; returns (lines, notes)."""
        resolved: List[str] = []
        notes: List[str] = []
        for raw in preferences:
            key = normalize_name(raw)
            if key in self._normalized_lines:
                resolved.append(self._normalized_lines[key])
            else:
                notes.append(f"Unknown line preference '{raw}' was ignored")
        return resolved, notes

    def query(
        self,
        text: str,
        mode: str = MODE_SHORTEST_DISTANCE,
        max_transfers: Optional[int] = None,
        line_preference: Optional[str] = None,
    ) -> QueryResult:
        """Run a full query: parse, validate, compute the path, fare and summary."""
        if mode not in VALID_MODES:
            raise LogicValidationError(f"Unknown mode '{mode}'")
        if max_transfers is not None and max_transfers < 0:
            raise LogicValidationError("Maximum transfers must not be negative")

        raw_start, raw_end = parse_query_input(text)
        start_name, start_note = self.resolve_station(raw_start, "Starting")
        end_name, end_note = self.resolve_station(raw_end, "Ending")
        notes = [note for note in (start_note, end_note) if note]

        if start_name == end_name:
            raise LogicValidationError("Starting station cannot be the same as the ending station")

        preferred, line_notes = self.resolve_lines(parse_line_preference(line_preference))
        notes.extend(line_notes)

        config = PathfindingConfig(mode=mode, max_transfers=max_transfers, preferred_lines=preferred)
        try:
            source = self.graph.number_of(start_name)
            target = self.graph.number_of(end_name)
            finder = ShortestPath(self.graph, source, config)
            nodes, edges = finder.path_with_edges(target)
        except PathNotFoundError as exc:
            raise NoRouteError(
                f"No route found from '{start_name}' to '{end_name}' with the given constraints"
            ) from exc

        route = build_route(self.graph, nodes, edges)
        summary = build_summary(route)
        query = Query(
            start_station=start_name,
            end_station=end_name,
            mode=mode,
            max_transfers=max_transfers,
            line_preference=line_preference,
        )
        return QueryResult(query=query, route=route, summary=summary, notes=notes)
