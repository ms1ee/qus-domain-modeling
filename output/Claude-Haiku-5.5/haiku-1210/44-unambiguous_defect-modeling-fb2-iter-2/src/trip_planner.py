"""Trip planning service.

``TripPlanner`` turns a ``Query`` (user-supplied station names and options)
into a fully described ``Path``: station sequence, line segments, transfers,
distance, transfer count, fare and estimated time.
"""

from dataclasses import dataclass
from typing import List, Optional, Set, Tuple

from data_manager import DataManager
from fare_calculator import Sum_money, calculate_estimated_time
from models import Path, Station, Transfer
from pathfinding import VALID_MODES, MODE_COMPREHENSIVE, PathfindingConfig, ShortestPath


class PlanningError(Exception):
    """Raised when a trip cannot be planned or priced."""


class StationNotFoundError(PlanningError):
    """Raised when a station name does not match any official station."""


@dataclass
class Query:
    """A user query. Station names may be non-standard; the planner resolves them."""

    start: str
    end: str
    mode: str = MODE_COMPREHENSIVE
    max_transfers: Optional[int] = None
    line_preference: Optional[str] = None


class TripPlanner:
    """Computes routes, transfers and fares using a ``DataManager``."""

    def __init__(self, data_manager: DataManager) -> None:
        self.data_manager = data_manager

    def _resolve(self, raw: str, role: str) -> str:
        """Resolve a station name or raise ``StationNotFoundError``."""
        resolved = self.data_manager.resolve_station(raw)
        if resolved is None:
            raise StationNotFoundError(
                f"{role} station '{(raw or '').strip()}' does not exist, "
                "please check the station name"
            )
        return resolved

    def plan(self, query: Query) -> Path:
        """Compute the path for ``query``.

        Raises:
            StationNotFoundError: if a station name is unknown.
            PlanningError: for logical errors, unsupported options, unreachable
                destinations or fare-calculation failures.
        """
        start = self._resolve(query.start, "Starting")
        end = self._resolve(query.end, "Ending")
        if start == end:
            raise PlanningError("Starting station cannot be the same as the ending station")
        if query.mode not in VALID_MODES:
            raise PlanningError(f"Unsupported mode '{query.mode}'")
        if query.max_transfers is not None and query.max_transfers < 0:
            raise PlanningError("Maximum transfers must not be negative")

        preference = (query.line_preference or "").strip()
        if preference and preference not in self.data_manager.line_names():
            raise PlanningError(f"Line '{preference}' does not exist")

        if self.data_manager.graph is None:
            raise PlanningError("Network graph is not available")

        try:
            config = PathfindingConfig(
                mode=query.mode,
                max_transfers=query.max_transfers,
                preferred_lines=[preference] if preference else [],
            )
            source = self.data_manager.station_to_number[start]
            target = self.data_manager.station_to_number[end]
            search = ShortestPath(self.data_manager.graph, source, config)
        except (ValueError, KeyError) as exc:
            raise PlanningError(f"Path calculation failed: {exc}") from exc

        if not search.has_path(target):
            hint = ""
            if query.max_transfers is not None:
                hint = f" within {query.max_transfers} transfer(s)"
            raise PlanningError(f"No route found between '{start}' and '{end}'{hint}")

        node_numbers, edges = search.path_with_edges(target)
        names = [self.data_manager.number_to_station[n] for n in node_numbers]
        stations = [
            Station(
                name=name,
                id=str(number),
                is_transfer=len(self.data_manager.get_station_lines(name)) > 1,
            )
            for name, number in zip(names, node_numbers)
        ]

        transfers = self._find_transfers(names, edges)
        segments = self._build_segments(names, edges)
        involved = self._unique_lines(edges)
        total_distance = float(sum(edge.distance for edge in edges))

        try:
            fare = Sum_money(total_distance)
            estimated = calculate_estimated_time(total_distance, len(transfers))
        except ValueError as exc:
            raise PlanningError(f"Fare calculation failed: {exc}") from exc

        if query.max_transfers is not None and len(transfers) > query.max_transfers:
            raise PlanningError(
                f"Route requires {len(transfers)} transfer(s), exceeding the limit of "
                f"{query.max_transfers}"
            )

        return Path(
            stations=stations,
            total_distance=total_distance,
            transfer_count=len(transfers),
            involved_lines=involved,
            estimated_time=estimated,
            fare=fare,
            transfers=transfers,
            segments=segments,
        )

    @staticmethod
    def _find_transfers(names: List[str], edges: list) -> List[Transfer]:
        """Identify transfer stations, where consecutive edges use different lines."""
        transfers: List[Transfer] = []
        for index in range(len(edges) - 1):
            current, following = edges[index], edges[index + 1]
            if current.line != following.line:
                transfers.append(
                    Transfer(
                        station=names[index + 1],
                        from_line=current.line,
                        to_line=following.line,
                    )
                )
        return transfers

    @staticmethod
    def _build_segments(names: List[str], edges: list) -> List[Tuple[str, List[str]]]:
        """Group the station sequence into consecutive single-line segments."""
        segments: List[Tuple[str, List[str]]] = []
        if not edges:
            return segments
        current_line = edges[0].line
        current_stations = [names[0]]
        for index, edge in enumerate(edges):
            current_stations.append(names[index + 1])
            next_line = edges[index + 1].line if index + 1 < len(edges) else None
            if next_line is not None and next_line != edge.line:
                segments.append((current_line, current_stations))
                current_line = next_line
                current_stations = [names[index + 1]]
        segments.append((current_line, current_stations))
        return segments

    @staticmethod
    def _unique_lines(edges: list) -> List[str]:
        """Return the distinct line names in order of first use."""
        seen: Set[str] = set()
        result: List[str] = []
        for edge in edges:
            if edge.line not in seen:
                seen.add(edge.line)
                result.append(edge.line)
        return result
