"""Query handling: input parsing, validation, path computation and route analysis."""

import difflib
import re
from typing import List, Optional, Tuple

from fare_calculator import calculate_estimated_time
from models import (
    InputFormatError,
    PathNotFoundError,
    QueryError,
    Query,
    Route,
    SameStationError,
    Transfer,
    UnknownStationError,
)
from network import SubwayNetwork
from pathfinding import VALID_MODES, PathfindingConfig, ShortestPath
from models import Edge, Graph

# Accepted separators between the starting and ending station.
_SEPARATOR_PATTERN = r"[;,；，]"


class QueryService:
    """Coordinates a passenger query from raw text to a computed route.

    Args:
        network: The subway network model used to resolve names and build the graph.
    """

    def __init__(self, network: SubwayNetwork):
        self.network = network
        self.graph: Graph = network.build_graph()

    # -- input handling -------------------------------------------------------

    @staticmethod
    def parse_input(text: Optional[str]) -> Tuple[str, str]:
        """Split 'Starting Station; Ending Station' into two raw station names.

        Raises:
            InputFormatError: If the text does not contain exactly two non-empty parts.
        """
        if text is None:
            raise InputFormatError(
                "Input format incorrect, please use 'Starting Station; Ending Station' format"
            )
        parts = [part.strip() for part in re.split(_SEPARATOR_PATTERN, text)]
        if len(parts) != 2 or not all(parts):
            raise InputFormatError(
                "Input format incorrect, please use 'Starting Station; Ending Station' format"
            )
        return parts[0], parts[1]

    def _resolve(self, raw: str, label: str, notes: List[str]) -> str:
        """Resolve a raw station name, recording a note when fuzzy matching was used."""
        try:
            name = self.network.resolve_station(raw)
        except UnknownStationError:
            raise UnknownStationError(
                f"{label} station '{raw}' does not exist, please check the station name"
            )
        if not self.network.is_standard_name(raw):
            notes.append(f"{label} station '{raw}' was matched to nearest station '{name}'")
        return name

    def _canonical_line(self, text: str) -> str:
        """Map a user-supplied line name to an official line name in the data."""
        lines = self.network.line_names()
        key = text.strip().lower()
        for line in lines:
            if line.lower() == key:
                return line
        matches = difflib.get_close_matches(text.strip(), lines, n=1, cutoff=0.5)
        if matches:
            return matches[0]
        raise QueryError(f"Line preference '{text}' does not exist in the network data")

    def build_query(
        self,
        text: Optional[str],
        mode: str = "shortest_distance",
        max_transfers: Optional[int] = None,
        line_preference: Optional[str] = None,
    ) -> Tuple[Query, List[str]]:
        """Validate raw input and build a Query.

        Returns:
            A tuple (query, notes). Notes describe fuzzy station matches.

        Raises:
            InputFormatError, UnknownStationError, SameStationError, QueryError.
        """
        notes: List[str] = []
        start_raw, end_raw = self.parse_input(text)
        start = self._resolve(start_raw, "Starting", notes)
        end = self._resolve(end_raw, "Ending", notes)
        if start == end:
            raise SameStationError("Starting station cannot be the same as the ending station")

        if mode not in VALID_MODES:
            raise QueryError(f"Unsupported mode '{mode}'")
        if max_transfers is not None and max_transfers < 0:
            raise QueryError("max_transfers must be non-negative")

        preference = self._canonical_line(line_preference) if line_preference else None
        query = Query(
            start_station=start,
            end_station=end,
            mode=mode,
            max_transfers=max_transfers,
            line_preference=preference,
        )
        return query, notes

    # -- path computation -----------------------------------------------------

    def run_query(self, query: Query) -> Route:
        """Compute the optimal route for a validated query.

        Raises:
            PathNotFoundError: If no route satisfies the constraints.
        """
        preferred = [query.line_preference] if query.line_preference else []
        config = PathfindingConfig(query.mode, query.max_transfers, preferred)

        source_num = self.network.number_of(query.start_station)
        target_num = self.network.number_of(query.end_station)
        sp = ShortestPath(self.graph, source_num, config)
        if not sp.has_path_to(target_num):
            raise PathNotFoundError(
                f"No route found from '{query.start_station}' to '{query.end_station}' "
                "with the given constraints"
            )

        numbers, edges = sp.path_with_edges(target_num)
        station_names = [self.network.name_of(num) for num in numbers]
        total_distance = sum(edge.distance for edge in edges)
        transfer_count = sp.get_transfer_count(target_num)
        estimated_time = calculate_estimated_time(total_distance, transfer_count)

        segments, transfers = self._analyze(station_names, edges)
        lines: List[str] = []
        for line, _ in segments:
            if line not in lines:
                lines.append(line)

        return Route(
            station_names=station_names,
            total_distance=total_distance,
            transfer_count=transfer_count,
            estimated_time=estimated_time,
            lines=lines,
            transfers=transfers,
            segments=segments,
        )

    def _analyze(
        self, station_names: List[str], edges: List[Edge]
    ) -> Tuple[List[Tuple[str, List[str]]], List[Transfer]]:
        """Split the path into same-line segments and collect transfer stations."""
        if not edges:
            return [(None, [station_names[0]])] if station_names else [], []

        segments: List[Tuple[str, List[str]]] = []
        transfers: List[Transfer] = []
        current_line = edges[0].line
        segment = [station_names[0]]

        for index, edge in enumerate(edges):
            if edge.line != current_line:
                segments.append((current_line, segment))
                transfer_station = station_names[index]
                transfers.append(
                    Transfer(transfer_station, self.graph.lines_of(transfer_station))
                )
                current_line = edge.line
                segment = [station_names[index]]
            segment.append(station_names[index + 1])

        segments.append((current_line, segment))
        return segments, transfers
