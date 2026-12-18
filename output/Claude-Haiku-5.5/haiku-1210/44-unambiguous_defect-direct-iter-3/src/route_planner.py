"""Route planning service: ties the network, path search and fare calculation together."""

from dataclasses import dataclass, field
from typing import List, Optional

from fare_calculator import FareError, Sum_money, calculate_estimated_time
from pathfinding import (
    MODE_SHORTEST_DISTANCE,
    PathfindingConfig,
    ShortestPath,
)


class RouteError(Exception):
    """Raised when a route cannot be planned or priced."""


@dataclass
class PathSummary:
    """Key information about a computed trip.

    Attributes:
        start / end: Official names of the start and end stations.
        mode: Path query mode used.
        max_transfers: Transfer limit used (None means unlimited).
        preferred_lines: Preferred lines used.
        stations: Ordered station names from start to end.
        distance_m: Total distance in meters.
        fare: Fare in yuan.
        transfer_count: Number of transfers.
        transfers: Dicts with keys station, from_line, to_line.
        lines: Distinct lines involved, in order of first use.
        segments: Dicts with keys line, start, end, station_count, distance_m, stations.
        estimated_minutes: Estimated travel time in minutes.
    """

    start: str
    end: str
    mode: str
    max_transfers: Optional[int]
    preferred_lines: List[str]
    stations: List[str]
    distance_m: int
    fare: int
    transfer_count: int
    transfers: List[dict] = field(default_factory=list)
    lines: List[str] = field(default_factory=list)
    segments: List[dict] = field(default_factory=list)
    estimated_minutes: float = 0.0

    @property
    def distance_km(self) -> float:
        """Total distance in kilometers."""
        return self.distance_m / 1000.0


def _resolve_station(network, raw_name, label):
    """Return (official name, station number) for user input."""
    canonical = network.standardize_station_name(raw_name)
    if canonical is None:
        raise RouteError(
            f"{label} station '{raw_name}' does not exist, please check the station name"
        )
    return canonical, network.station_to_number[canonical]


def _build_segments(names, edges):
    """Group consecutive edges of the same line into travel segments."""
    segments = []
    if not edges:
        return segments
    start_idx = 0
    for i in range(1, len(edges) + 1):
        if i == len(edges) or edges[i].line != edges[i - 1].line:
            seg_edges = edges[start_idx:i]
            seg_stations = names[start_idx:i + 1]
            segments.append({
                "line": seg_edges[0].line,
                "start": seg_stations[0],
                "end": seg_stations[-1],
                "station_count": len(seg_stations),
                "distance_m": sum(e.distance for e in seg_edges),
                "stations": seg_stations,
            })
            start_idx = i
    return segments


def build_path_summary(network, nodes, edges, start, end, config) -> PathSummary:
    """Create a ``PathSummary`` from a station/edge path.

    Raises:
        RouteError: If the fare cannot be calculated.
    """
    names = [network.station_name(number) for number in nodes]
    total = sum(edge.distance for edge in edges)
    try:
        fare = Sum_money(total)
    except FareError as exc:
        raise RouteError(f"Fare calculation failed: {exc}") from exc

    transfers = []
    for i in range(1, len(edges)):
        if edges[i].line != edges[i - 1].line:
            transfers.append({
                "station": names[i],
                "from_line": edges[i - 1].line,
                "to_line": edges[i].line,
            })

    lines = []
    for edge in edges:
        if edge.line not in lines:
            lines.append(edge.line)

    estimated = calculate_estimated_time(total, len(transfers))
    return PathSummary(
        start=start,
        end=end,
        mode=config.mode,
        max_transfers=config.max_transfers,
        preferred_lines=list(config.preferred_lines),
        stations=names,
        distance_m=int(total),
        fare=fare,
        transfer_count=len(transfers),
        transfers=transfers,
        lines=lines,
        segments=_build_segments(names, edges),
        estimated_minutes=estimated,
    )


def plan_route(network, start_name, end_name, mode=MODE_SHORTEST_DISTANCE,
               max_transfers=None, preferred_lines=None) -> PathSummary:
    """Compute a route between two stations and summarise it.

    Args:
        network: A ``SubwayNetwork``.
        start_name: Starting station name (any accepted spelling).
        end_name: Ending station name.
        mode: Path query mode.
        max_transfers: Optional transfer limit.
        preferred_lines: Optional list of preferred line names.

    Returns:
        A ``PathSummary`` describing the trip.

    Raises:
        RouteError: On invalid input, unreachable destinations or calculation errors.
    """
    start, start_no = _resolve_station(network, start_name, "Starting")
    end, end_no = _resolve_station(network, end_name, "Ending")
    if start_no == end_no:
        raise RouteError("Starting station cannot be the same as the ending station")
    try:
        config = PathfindingConfig(mode, max_transfers, preferred_lines)
        search = ShortestPath(network.graph, start_no, config)
    except ValueError as exc:
        raise RouteError(str(exc)) from exc
    if not search.has_path_to(end_no):
        raise RouteError(
            f"No route found from '{start}' to '{end}' under the current constraints"
        )
    nodes, edges = search.path_with_edges(end_no)
    return build_path_summary(network, nodes, edges, start, end, config)
