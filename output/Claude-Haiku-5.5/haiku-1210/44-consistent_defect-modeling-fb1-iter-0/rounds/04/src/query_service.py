"""
Query service: turns user input into a complete route result.

The service resolves (possibly misspelled) station names, runs the path
calculation, derives transfer and line segment details and computes the fare
and estimated travel time.
"""

import difflib
import re
from dataclasses import dataclass, field

from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import (MODE_SHORTEST_DISTANCE, VALID_MODES,
                         PathfindingConfig, ShortestPath)

FORMAT_ERROR_MESSAGE = ("Input format incorrect, please use "
                        "'Starting Station; Ending Station' format")
SEPARATOR_PATTERN = r"[;,\uff1b\uff0c]"  # ';', ',', full-width ';' and ','


class QueryError(Exception):
    """Raised for any user-facing query problem (format, station, path, fare)."""


@dataclass
class TransferInfo:
    """A line change at a station."""

    station: str
    from_line: str
    to_line: str


@dataclass
class Segment:
    """A continuous ride on one line."""

    line: str
    start_station: str
    end_station: str
    distance_m: float
    stop_count: int


@dataclass
class RouteResult:
    """Complete result of a route query."""

    start_input: str
    end_input: str
    start_station: str
    end_station: str
    mode: str
    max_transfers: int | None
    line_preference: str | None
    stations: list = field(default_factory=list)     # start -> end order
    segments: list = field(default_factory=list)
    transfers: list = field(default_factory=list)
    lines: list = field(default_factory=list)
    total_distance_m: float = 0.0
    transfer_count: int = 0
    fare_yuan: int = 0
    estimated_time_min: float = 0.0

    def summary(self):
        """Return the key figures of the route as a dictionary."""
        return {
            "total_distance_m": self.total_distance_m,
            "total_fare_yuan": self.fare_yuan,
            "transfer_count": self.transfer_count,
            "estimated_time_min": round(self.estimated_time_min, 2),
        }


def parse_query(text):
    """
    Split user input of the form 'Starting Station; Ending Station'.

    Returns:
        tuple[str, str]: (starting station text, ending station text).

    Raises:
        QueryError: If the input does not contain exactly two non-empty parts.
    """
    if text is None or not text.strip():
        raise QueryError(FORMAT_ERROR_MESSAGE)
    parts = [part.strip() for part in re.split(SEPARATOR_PATTERN, text)]
    if len(parts) != 2 or not all(parts):
        raise QueryError(FORMAT_ERROR_MESSAGE)
    return parts[0], parts[1]


def _normalize_station(name):
    """Normalize a station name for lenient matching."""
    key = re.sub(r"\s+", "", name).lower()
    if key.endswith("站"):
        key = key[:-1]
    return key


def _normalize_line(name):
    """Normalize a line name for lenient matching (e.g. 'line 1' == 'Line1')."""
    return re.sub(r"\s+", "", name).lower()


def _build_segments(edges, number_to_station):
    """Group consecutive edges on the same line into segments (edges in start -> end order)."""
    segments = []
    for edge in edges:
        end_name = number_to_station[edge.dest]
        if segments and segments[-1].line == edge.line:
            segment = segments[-1]
            segment.end_station = end_name
            segment.distance_m += edge.distance
            segment.stop_count += 1
        else:
            segments.append(Segment(edge.line, number_to_station[edge.source],
                                    end_name, float(edge.distance), 1))
    return segments


class QueryService:
    """
    Executes route queries against a SubwayNetwork.

    Args:
        network: SubwayNetwork built by DataManager.
        max_transfers: Optional maximum number of transfers.
        line_preference: Optional preferred line name (e.g. "Line 1").
    """

    def __init__(self, network, max_transfers=None, line_preference=None):
        if max_transfers is not None and max_transfers < 0:
            raise QueryError("max_transfers must not be negative")
        self.network = network
        self.max_transfers = max_transfers
        self._station_keys = {}
        for name in network.station_names():
            self._station_keys.setdefault(_normalize_station(name), name)
        self._line_keys = {_normalize_line(line): line for line in network.lines()}
        self.line_preference = None
        if line_preference:
            self.line_preference = self.canonical_line(line_preference)

    def canonical_line(self, line_name):
        """Return the official line name matching the given text."""
        line = self._line_keys.get(_normalize_line(line_name))
        if line is None:
            raise QueryError(f"Line '{line_name}' does not exist")
        return line

    def resolve_station(self, raw_name, role="Starting"):
        """
        Map user input to an official station name.

        Exact names are used directly; otherwise normalized and then fuzzy
        matching selects the nearest station.

        Raises:
            QueryError: If no station is close enough.
        """
        name = raw_name.strip()
        if name in self.network.station_to_number:
            return name
        key = _normalize_station(name)
        if key in self._station_keys:
            return self._station_keys[key]
        matches = difflib.get_close_matches(key, list(self._station_keys), n=1, cutoff=0.5)
        if matches:
            return self._station_keys[matches[0]]
        raise QueryError(f"{role} station '{raw_name}' does not exist, "
                         f"please check the station name")

    def query(self, start_raw, end_raw, mode=MODE_SHORTEST_DISTANCE):
        """
        Compute the complete route between two stations.

        Raises:
            QueryError: For invalid input, unknown stations, unreachable routes
                        or calculation failures.
        """
        if mode not in VALID_MODES:
            raise QueryError(f"Unsupported mode '{mode}'")
        start = self.resolve_station(start_raw, "Starting")
        end = self.resolve_station(end_raw, "Ending")
        if start == end:
            raise QueryError("Starting station cannot be the same as the ending station")

        config = PathfindingConfig(
            mode=mode,
            max_transfers=self.max_transfers,
            preferred_lines=[self.line_preference] if self.line_preference else [],
        )
        source = self.network.station_to_number[start]
        target = self.network.station_to_number[end]
        try:
            sp = ShortestPath(self.network.graph, source, config)
        except (ValueError, KeyError) as exc:
            raise QueryError(f"Path calculation failed: {exc}") from exc

        if not sp.has_path_to(target):
            if self.max_transfers is not None:
                raise QueryError(f"No route found within {self.max_transfers} transfer(s)")
            raise QueryError(f"No route found between '{start}' and '{end}'")

        # Backtracked path is target -> source; reverse it to start -> end order.
        numbers, edges = sp.path_with_edges(target)
        numbers = list(reversed(numbers))
        edges = list(reversed(edges))

        names = self.network.number_to_station
        stations = [names[number] for number in numbers]
        segments = _build_segments(edges, names)

        transfers = []
        for index in range(len(edges) - 1):
            if edges[index].line != edges[index + 1].line:
                transfers.append(TransferInfo(names[edges[index].dest],
                                              edges[index].line,
                                              edges[index + 1].line))
        lines = []
        for edge in edges:
            if edge.line not in lines:
                lines.append(edge.line)

        total_distance = float(sum(edge.distance for edge in edges))
        transfer_count = len(transfers)
        try:
            fare = Sum_money(total_distance)
            estimated = calculate_estimated_time(total_distance, transfer_count)
        except ValueError as exc:
            raise QueryError(f"Fare calculation failed: {exc}") from exc

        return RouteResult(
            start_input=start_raw.strip(),
            end_input=end_raw.strip(),
            start_station=start,
            end_station=end,
            mode=mode,
            max_transfers=self.max_transfers,
            line_preference=self.line_preference,
            stations=stations,
            segments=segments,
            transfers=transfers,
            lines=lines,
            total_distance_m=total_distance,
            transfer_count=transfer_count,
            fare_yuan=fare,
            estimated_time_min=estimated,
        )
