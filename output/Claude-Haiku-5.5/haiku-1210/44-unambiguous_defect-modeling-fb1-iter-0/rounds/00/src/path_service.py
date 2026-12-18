"""Path query service: resolves stations, runs Dijkstra and builds full Path results."""

from __future__ import annotations

from models import Path, PathSegment, Station, TransferInfo
from errors import (
    FareCalculationError,
    PathCalculationError,
    PathNotFoundError,
    SameStationError,
    SubwayError,
)
from fare_calculator import Sum_money, calculate_estimated_time
from models import Edge
from pathfinding import PathfindingConfig, ShortestPath


class PathService:
    """Combines the network data, the path algorithm and the fare module.

    Attributes:
        data_manager: DataManager holding the loaded network.
    """

    def __init__(self, data_manager) -> None:
        self.data_manager = data_manager

    def find_path(
        self,
        start_name: str,
        end_name: str,
        config: PathfindingConfig | None = None,
    ) -> Path:
        """Compute the route between two official station names.

        Raises:
            SameStationError: If start and end are the same station.
            StationNotFoundError: If a station is unknown.
            PathNotFoundError: If no route satisfies the constraints.
            PathCalculationError: If the search fails unexpectedly.
        """
        dm = self.data_manager
        if dm.graph is None:
            raise PathCalculationError("Network graph has not been built")
        if start_name == end_name:
            raise SameStationError("Starting station cannot be the same as the ending station")

        source = dm.number_of(start_name)
        target = dm.number_of(end_name)
        try:
            search = ShortestPath(dm.graph, source, config)
            nodes, edges = search.path_with_edges(target)
        except SubwayError:
            raise
        except Exception as exc:
            raise PathCalculationError(f"Path calculation failed: {exc}") from exc

        if not edges:
            limit = search.config.max_transfers
            if limit is not None:
                raise PathNotFoundError(
                    f"No route found from '{start_name}' to '{end_name}' within {limit} transfer(s)"
                )
            raise PathNotFoundError(f"No route found from '{start_name}' to '{end_name}'")

        return self._build_path(nodes, edges)

    def _build_path(self, nodes: list[int], edges: list[Edge]) -> Path:
        """Turn raw station numbers and edges into a fully described Path."""
        dm = self.data_manager
        names = [dm.name_of(node) for node in nodes]

        station_sequence = []
        for node, name in zip(nodes, names):
            lines = dm.lines_of(name)
            station_sequence.append(
                Station(
                    station_id=node,
                    name=name,
                    is_transfer_station=len(lines) > 1,
                    lines=lines,
                )
            )

        segments: list[PathSegment] = []
        for edge in edges:
            source_name = dm.name_of(edge.source)
            dest_name = dm.name_of(edge.dest)
            if segments and segments[-1].line == edge.line:
                segments[-1].stations.append(dest_name)
                segments[-1].distance += edge.distance
            else:
                segments.append(
                    PathSegment(line=edge.line, stations=[source_name, dest_name], distance=float(edge.distance))
                )

        transfers = [
            TransferInfo(
                station=segments[i].start_station,
                from_line=segments[i - 1].line,
                to_line=segments[i].line,
            )
            for i in range(1, len(segments))
        ]
        transfer_count = len(transfers)
        total_distance = float(sum(edge.distance for edge in edges))

        try:
            fare = Sum_money(total_distance)
        except FareCalculationError as exc:
            raise FareCalculationError(f"Fare calculation failed: {exc}") from exc
        try:
            estimated_time = calculate_estimated_time(total_distance, transfer_count)
        except FareCalculationError as exc:
            raise FareCalculationError(f"Time estimation failed: {exc}") from exc

        return Path(
            station_sequence=station_sequence,
            total_distance=total_distance,
            transfer_count=transfer_count,
            estimated_time=estimated_time,
            fare=fare,
            segments=segments,
            transfers=transfers,
        )
