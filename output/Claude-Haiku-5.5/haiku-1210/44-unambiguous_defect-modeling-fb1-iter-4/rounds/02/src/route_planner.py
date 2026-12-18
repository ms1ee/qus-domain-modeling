"""Route planning: validates a query, runs Dijkstra, and assembles a Path."""

from typing import List, Optional

from data_manager import DataManager
from fare_calculator import Sum_money, calculate_estimated_time
from models import (
    FareCalculationError,
    InputValidationError,
    Path,
    PathNotFoundError,
    PathSegment,
    Query,
    TransferInfo,
)
from pathfinding import VALID_MODES, PathfindingConfig, ShortestPath


class RoutePlanner:
    """Computes complete routes (stations, segments, transfers, fare) for queries."""

    def __init__(self, data_manager: DataManager) -> None:
        self.dataManager = data_manager

    def resolve_preferred_lines(self, raw: Optional[str]) -> List[str]:
        """Parse a comma-separated line preference into official line names.

        Raises:
            InputValidationError: If a line name does not exist.
        """
        if raw is None or not str(raw).strip():
            return []
        resolved: List[str] = []
        for part in str(raw).split(","):
            part = part.strip()
            if not part:
                continue
            name = self.dataManager.standardize_line_name(part)
            if name is None:
                raise InputValidationError(
                    f"Line '{part}' does not exist, please check the line name"
                )
            if name not in resolved:
                resolved.append(name)
        return resolved

    def plan(self, query: Query) -> Path:
        """Compute the route for a query.

        Raises:
            InputValidationError: For invalid stations, mode, or limits.
            PathNotFoundError: If no route satisfies the constraints.
            FareCalculationError: If the fare cannot be computed.
        """
        dm = self.dataManager
        if query.mode not in VALID_MODES:
            raise InputValidationError(f"Unknown mode '{query.mode}'")
        if query.maxTransfers is not None and query.maxTransfers < 0:
            raise InputValidationError("Maximum transfers cannot be negative")

        start = dm.standardize_station_name(query.startStation)
        if start is None:
            raise InputValidationError(
                f"Starting station '{query.startStation}' does not exist, "
                "please check the station name"
            )
        end = dm.standardize_station_name(query.endStation)
        if end is None:
            raise InputValidationError(
                f"Ending station '{query.endStation}' does not exist, "
                "please check the station name"
            )
        if start == end:
            raise InputValidationError("Starting station cannot be the same as the ending station")

        preferred = self.resolve_preferred_lines(query.linePreference)
        config = PathfindingConfig(
            mode=query.mode,
            max_transfers=query.maxTransfers,
            preferred_lines=preferred,
        )

        source = dm.get_station_number(start)
        target = dm.get_station_number(end)
        try:
            search = ShortestPath(dm.graph, source, config)
        except ValueError as exc:
            raise PathNotFoundError(f"Path calculation failed: {exc}") from exc

        if not search.has_path_to(target):
            raise PathNotFoundError(
                f"No route found from '{start}' to '{end}' with the given constraints"
            )
        node_ids, edges = search.path_with_edges(target)
        return self._assemble(node_ids, edges)

    def _assemble(self, node_ids: List[int], edges: list) -> Path:
        """Turn station numbers and edges into a Path with segments and transfers."""
        dm = self.dataManager
        names = [dm.get_station_name(n) for n in node_ids]
        segments: List[PathSegment] = []
        transfers: List[TransferInfo] = []

        for index, edge in enumerate(edges):
            if segments and segments[-1].line == edge.line:
                segment = segments[-1]
                segment.endStation = names[index + 1]
                segment.distanceMeters += edge.weight
                segment.hopCount += 1
            else:
                if segments:
                    station = names[index]
                    transfers.append(
                        TransferInfo(
                            stationName=station,
                            fromLine=segments[-1].line,
                            toLine=edge.line,
                            stationLines=dm.get_station_lines(station),
                        )
                    )
                segments.append(
                    PathSegment(
                        order=len(segments) + 1,
                        line=edge.line,
                        startStation=names[index],
                        endStation=names[index + 1],
                        distanceMeters=edge.weight,
                        hopCount=1,
                    )
                )

        total_distance = sum(edge.weight for edge in edges)
        transfer_count = len(transfers)
        try:
            fare = Sum_money(total_distance)
        except FareCalculationError:
            raise
        estimated = calculate_estimated_time(total_distance, transfer_count)

        lines: List[str] = []
        for segment in segments:
            if segment.line not in lines:
                lines.append(segment.line)

        return Path(
            stations=names,
            segments=segments,
            transfers=transfers,
            totalDistanceMeters=round(total_distance, 1),
            totalFare=fare,
            transferCount=transfer_count,
            estimatedTimeMinutes=estimated,
            lines=lines,
        )
