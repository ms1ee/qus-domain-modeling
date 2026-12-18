"""Query orchestration: validates a route request, computes the path and fare, and builds the result."""

from errors import (
    LogicalInputError,
    PathCalculationError,
    PathNotFoundError,
    StationNotFoundError,
)
from fare_calculator import Sum_money, calculate_estimated_time
from pathfinding import (
    MODE_SHORTEST_DISTANCE,
    VALID_MODES,
    PathfindingConfig,
    ShortestPath,
)


def build_segments(station_names, edges):
    """Group a route into line segments.

    Args:
        station_names: station names along the route (length ``len(edges) + 1``).
        edges: the traversed ``Edge`` objects in order.

    Returns:
        A list of dicts with keys ``line``, ``from``, ``to``, ``stations``, ``distance_m``.
    """
    segments = []
    for index, edge in enumerate(edges):
        if not segments or segments[-1]["line"] != edge.line:
            segments.append({
                "line": edge.line,
                "from": station_names[index],
                "to": station_names[index + 1],
                "stations": [station_names[index]],
                "distance_m": 0,
            })
        segment = segments[-1]
        segment["to"] = station_names[index + 1]
        segment["stations"].append(station_names[index + 1])
        segment["distance_m"] += edge.distance
    return segments


def build_transfers(segments):
    """Return one record per transfer station: where and between which lines."""
    transfers = []
    for current, following in zip(segments, segments[1:]):
        transfers.append({
            "station": current["to"],
            "from_line": current["line"],
            "to_line": following["line"],
        })
    return transfers


class QueryService:
    """Computes complete route answers for station pairs."""

    def __init__(self, network, max_transfers=None, preferred_lines=None):
        self.network = network
        self.max_transfers = max_transfers
        self.preferred_lines = list(preferred_lines or [])

    def query(self, start_name, end_name, mode=MODE_SHORTEST_DISTANCE) -> dict:
        """Compute the route between two official station names.

        Returns:
            A dictionary with keys ``query``, ``path``, ``distance_m``,
            ``distance_km``, ``fare``, ``estimated_time_min``, ``transfer_count``,
            ``lines``, ``segments`` and ``transfers``.

        Raises:
            LogicalInputError, StationNotFoundError, PathNotFoundError,
            PathCalculationError, FareCalculationError.
        """
        if start_name == end_name:
            raise LogicalInputError("Starting station cannot be the same as the ending station")
        if mode not in VALID_MODES:
            raise PathCalculationError(f"Unknown query mode '{mode}'")

        source = self.network.get_number(start_name)
        target = self.network.get_number(end_name)
        config = PathfindingConfig(mode=mode,
                                   max_transfers=self.max_transfers,
                                   preferred_lines=self.preferred_lines)
        try:
            finder = ShortestPath(self.network.graph, source, config)
        except ValueError as exc:
            raise PathCalculationError(str(exc)) from exc

        if not finder.has_path_to(target):
            if self.max_transfers is not None:
                raise PathNotFoundError(
                    f"No route from '{start_name}' to '{end_name}' within "
                    f"{self.max_transfers} transfer(s)")
            raise PathNotFoundError(f"No route from '{start_name}' to '{end_name}'")

        try:
            station_numbers, edges = finder.path_with_edges(target)
            transfer_count = finder.get_transfer_count(target)
        except PathNotFoundError:
            raise
        except Exception as exc:  # defensive: unexpected internal failure
            raise PathCalculationError(f"Path calculation failed: {exc}") from exc

        path = [self.network.get_name(number) for number in station_numbers]
        distance_m = sum(edge.distance for edge in edges)
        segments = build_segments(path, edges)
        transfers = build_transfers(segments)

        lines_involved = []
        for edge in edges:
            if edge.line not in lines_involved:
                lines_involved.append(edge.line)

        fare = Sum_money(distance_m)
        estimated_time = calculate_estimated_time(distance_m, transfer_count)

        return {
            "query": {
                "start": start_name,
                "end": end_name,
                "mode": mode,
                "max_transfers": self.max_transfers,
                "line_preference": self.preferred_lines[0] if self.preferred_lines else None,
            },
            "path": path,
            "distance_m": distance_m,
            "distance_km": round(distance_m / 1000.0, 3),
            "fare": fare,
            "estimated_time_min": round(estimated_time, 1),
            "transfer_count": transfer_count,
            "lines": lines_involved,
            "segments": segments,
            "transfers": transfers,
        }
