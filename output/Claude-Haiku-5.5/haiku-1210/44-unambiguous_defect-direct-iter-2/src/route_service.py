"""Route query service: validates stations, computes the route and the fare."""

from __future__ import annotations

import difflib
from typing import Dict, List, Optional, Sequence

from fare_calculator import Sum_money, calculate_estimated_time, describe_fare_tier
from models import Edge, canonical_line_name, line_key
from pathfinding import PathfindingConfig, ShortestPath


class QueryError(Exception):
    """Raised for any user-facing query failure (validation, no route, fare error)."""


class RouteResult:
    """The outcome of a route query.

    Attributes:
        start / end: Canonical names of the starting and ending stations.
        mode: Path query mode used.
        max_transfers: Transfer limit used (None for unlimited).
        line_preference: Preferred line names used in the query.
        station_names: Ordered station names from start to end.
        edges: Ordered edges of the route.
        distance_m: Total distance in meters.
        fare: Fare in yuan.
        fare_tier: Description of the fare tier.
        transfer_count: Number of line changes.
        estimated_time: Estimated travel time in minutes.
        transfers: List of dicts with keys station, from_line, to_line.
        lines: Ordered list of distinct lines used.
    """

    def __init__(
        self,
        start: str,
        end: str,
        mode: str,
        max_transfers: Optional[int],
        line_preference: List[str],
        station_names: List[str],
        edges: List[Edge],
        distance_m: int,
        fare: int,
        fare_tier: str,
        transfer_count: int,
        estimated_time: float,
        transfers: List[Dict[str, str]],
        lines: List[str],
    ) -> None:
        self.start = start
        self.end = end
        self.mode = mode
        self.max_transfers = max_transfers
        self.line_preference = line_preference
        self.station_names = station_names
        self.edges = edges
        self.distance_m = distance_m
        self.fare = fare
        self.fare_tier = fare_tier
        self.transfer_count = transfer_count
        self.estimated_time = estimated_time
        self.transfers = transfers
        self.lines = lines

    @property
    def distance_km(self) -> float:
        """Total distance in kilometers."""
        return self.distance_m / 1000.0


def _resolve_or_fail(network, name: str, role: str) -> str:
    """Return the canonical station name or raise a helpful QueryError."""
    canonical = network.resolve_station(name)
    if canonical is not None:
        return canonical
    message = "%s station '%s' does not exist, please check the station name" % (role, name)
    suggestions = difflib.get_close_matches(str(name).strip(), network.all_station_names(), n=3, cutoff=0.6)
    if suggestions:
        message += " (did you mean: %s?)" % ", ".join(suggestions)
    raise QueryError(message)


def _find_transfers(station_names: Sequence[str], edges: Sequence[Edge]) -> List[Dict[str, str]]:
    """Identify stations where the route changes line."""
    transfers = []
    for index in range(1, len(edges)):
        previous = edges[index - 1]
        current = edges[index]
        if line_key(previous.line) != line_key(current.line):
            transfers.append(
                {
                    "station": station_names[index],
                    "from_line": canonical_line_name(previous.line),
                    "to_line": canonical_line_name(current.line),
                }
            )
    return transfers


def _unique_lines(edges: Sequence[Edge]) -> List[str]:
    """Return distinct line names in order of first use."""
    seen = set()
    result = []
    for edge in edges:
        key = line_key(edge.line)
        if key not in seen:
            seen.add(key)
            result.append(canonical_line_name(edge.line))
    return result


def find_route(network, start_name: str, end_name: str, config: Optional[PathfindingConfig] = None) -> RouteResult:
    """Validate the stations, compute the optimal route and its fare.

    Args:
        network: A ``SubwayNetwork`` instance.
        start_name: Starting station name (any accepted spelling).
        end_name: Ending station name (any accepted spelling).
        config: Path query configuration; defaults to shortest distance.

    Returns:
        A ``RouteResult`` describing the route.

    Raises:
        QueryError: If validation fails, no route exists or a calculation fails.
    """
    config = config if config is not None else PathfindingConfig()
    start = _resolve_or_fail(network, start_name, "Starting")
    end = _resolve_or_fail(network, end_name, "Ending")
    if start == end:
        raise QueryError("Starting station cannot be the same as the ending station")

    try:
        target = network.station_number(end)
        search = ShortestPath(network.graph, network.station_number(start), config)
    except ValueError as exc:
        raise QueryError("Invalid query configuration: %s" % exc) from exc
    except KeyError as exc:
        raise QueryError("Station lookup failed: %s" % exc) from exc

    if not search.has_path_to(target):
        raise QueryError("No route found from '%s' to '%s' under the current settings" % (start, end))

    try:
        numbers, edges = search.path_with_edges(target)
        distance = int(search.dist_to[target])
        transfer_count = search.get_transfer_count(target)
    except Exception as exc:  # defensive: unexpected search failure
        raise QueryError("Path calculation failed: %s" % exc) from exc

    station_names = [network.station_name(n) for n in numbers]

    try:
        fare = Sum_money(distance)
        fare_tier = describe_fare_tier(distance)
        estimated_time = calculate_estimated_time(distance, transfer_count)
    except Exception as exc:
        raise QueryError("Fare calculation failed: %s" % exc) from exc

    return RouteResult(
        start=start,
        end=end,
        mode=config.mode,
        max_transfers=config.max_transfers,
        line_preference=list(config.preferred_lines),
        station_names=station_names,
        edges=edges,
        distance_m=distance,
        fare=fare,
        fare_tier=fare_tier,
        transfer_count=transfer_count,
        estimated_time=estimated_time,
        transfers=_find_transfers(station_names, edges),
        lines=_unique_lines(edges),
    )
