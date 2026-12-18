"""Query service: resolves station names, runs Dijkstra and assembles results."""

from __future__ import annotations

from dataclasses import dataclass

from errors import (
    FareCalculationError,
    NoPathError,
    PathCalculationError,
    SameStationError,
    StationNotFoundError,
)
from fare_calculator import Sum_money, calculate_estimated_time
from network import SubwayNetwork
from pathfinding import PathfindingConfig, ShortestPath


@dataclass
class QueryResult:
    """Complete result of a single route query."""

    start: str
    end: str
    mode: str
    max_transfers: int | None
    line_preference: list[str]
    stations: list[str]
    distance_m: float
    fare: int
    transfer_count: int
    estimated_time_min: float
    lines: list[str]
    transfers: list[dict]
    segments: list[dict]

    @property
    def distance_km(self) -> float:
        """Total distance in kilometers."""
        return self.distance_m / 1000.0

    def summary(self) -> dict:
        """Key figures: distance (km), fare, transfers and estimated time."""
        return {
            "total_distance_km": round(self.distance_km, 2),
            "fare": self.fare,
            "transfer_count": self.transfer_count,
            "estimated_time_min": self.estimated_time_min,
        }


class SubwayQueryService:
    """Answers route queries against a SubwayNetwork."""

    def __init__(self, network: SubwayNetwork) -> None:
        self.network = network

    def _resolve(self, user_input: str, role: str) -> str:
        """Standardize a user-supplied station name or raise StationNotFoundError."""
        name = self.network.find_station(user_input)
        if name is None:
            raise StationNotFoundError(role, user_input.strip())
        return name

    def query(
        self,
        start_input: str,
        end_input: str,
        config: PathfindingConfig | None = None,
    ) -> QueryResult:
        """Compute the optimal route, transfers, distance, fare and time.

        Raises:
            StationNotFoundError: if either station name is unknown.
            SameStationError: if start and end are the same station.
            NoPathError: if no route satisfies the constraints.
            PathCalculationError: if path computation fails.
            FareCalculationError: if the fare cannot be computed.
        """
        config = config if config is not None else PathfindingConfig()
        start = self._resolve(start_input, "Starting")
        end = self._resolve(end_input, "Ending")
        if start == end:
            raise SameStationError()

        graph = self.network.graph
        src_no = self.network.number_of(start)
        dst_no = self.network.number_of(end)

        try:
            sp = ShortestPath(graph, src_no, config)
            if not sp.has_path_to(dst_no):
                raise NoPathError(
                    f"no route from '{start}' to '{end}' under the current constraints"
                )
            nodes, edges = sp.path_with_edges(dst_no)
        except NoPathError:
            raise
        except Exception as exc:  # pragma: no cover - defensive wrapper
            raise PathCalculationError(f"path calculation failed: {exc}") from exc

        station_names = [self.network.name_of(n) for n in nodes]
        distance = float(sum(e.weight for e in edges))

        transfers: list[dict] = []
        for i in range(1, len(edges)):
            if edges[i].line != edges[i - 1].line:
                transfers.append({
                    "station": station_names[i],
                    "from_line": edges[i - 1].line,
                    "to_line": edges[i].line,
                })
        transfer_count = len(transfers)

        segments: list[dict] = []
        current: dict | None = None
        for i, edge in enumerate(edges):
            if current is None or current["line"] != edge.line:
                current = {
                    "line": edge.line,
                    "from": station_names[i],
                    "to": station_names[i + 1],
                    "stations": [station_names[i], station_names[i + 1]],
                    "distance_m": 0.0,
                }
                segments.append(current)
            else:
                current["to"] = station_names[i + 1]
                current["stations"].append(station_names[i + 1])
            current["distance_m"] += edge.weight

        lines: list[str] = []
        for edge in edges:
            if edge.line not in lines:
                lines.append(edge.line)

        try:
            fare = Sum_money(distance)
        except (TypeError, ValueError) as exc:
            raise FareCalculationError(f"fare calculation failed: {exc}") from exc

        estimated = calculate_estimated_time(distance, transfer_count)

        return QueryResult(
            start=start,
            end=end,
            mode=config.mode,
            max_transfers=config.max_transfers,
            line_preference=list(config.preferred_lines),
            stations=station_names,
            distance_m=distance,
            fare=fare,
            transfer_count=transfer_count,
            estimated_time_min=estimated,
            lines=lines,
            transfers=transfers,
            segments=segments,
        )
