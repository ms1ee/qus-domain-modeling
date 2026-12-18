"""Route query service: ties together network, path search and fare calculation."""
from __future__ import annotations

from dataclasses import dataclass

try:
    from .fare_calculator import Sum_money, calculate_estimated_time
    from .network import SubwayNetwork
    from .pathfinding import PathfindingConfig, ShortestPath
except ImportError:  # imported as top-level modules with src/ on sys.path
    from fare_calculator import Sum_money, calculate_estimated_time
    from network import SubwayNetwork
    from pathfinding import PathfindingConfig, ShortestPath


class RouteError(Exception):
    """Raised when a route query cannot be answered."""


class StationNotFoundError(RouteError):
    """Raised when a queried station does not exist."""


@dataclass
class Segment:
    """A maximal run of consecutive stations travelled on one line."""

    line: str
    from_station: str
    to_station: str
    distance_m: int
    stops: int


@dataclass
class TransferInfo:
    """A transfer point where the passenger changes from one line to another."""

    station: str
    from_line: str
    to_line: str


@dataclass
class RouteResult:
    """Full result of a route query."""

    start: str
    end: str
    config: PathfindingConfig
    stations: list[str]
    segments: list[Segment]
    transfers: list[TransferInfo]
    lines: list[str]
    distance_m: int
    fare: int
    transfer_count: int
    estimated_time: float

    @property
    def transfer_stations(self) -> list[str]:
        """Names of the transfer stations in travel order."""
        return [t.station for t in self.transfers]


class RouteService:
    """Answers route and fare queries against a ``SubwayNetwork``."""

    def __init__(self, network: SubwayNetwork) -> None:
        self.network = network

    def resolve_station(self, name: str, role: str) -> str:
        """Standardise a station name or raise ``StationNotFoundError``."""
        std = self.network.standardize_station(name)
        if std is None:
            raise StationNotFoundError(
                f"{role} station '{name}' does not exist, please check the station name"
            )
        return std

    def query(self, start: str, end: str, config: PathfindingConfig | None = None) -> RouteResult:
        """Compute the optimal route, fare and summary between two stations.

        Raises:
            StationNotFoundError: If a station name is unknown.
            RouteError: For identical stations, unreachable targets or calculation errors.
        """
        config = config or PathfindingConfig()
        start_std = self.resolve_station(start, "Starting")
        end_std = self.resolve_station(end, "Ending")
        if start_std == end_std:
            raise RouteError("Starting station cannot be the same as the ending station")

        try:
            target = self.network.number_of(end_std)
            sp = ShortestPath(self.network.graph, self.network.number_of(start_std), config)
            if not sp.has_path_to(target):
                if config.max_transfers is not None:
                    raise RouteError(
                        f"No route found between '{start_std}' and '{end_std}' "
                        f"within {config.max_transfers} transfer(s)"
                    )
                raise RouteError(f"No route found between '{start_std}' and '{end_std}'")
            numbers, edges = sp.path_with_edges(target)
            transfer_count = sp.get_transfer_count(target)
        except RouteError:
            raise
        except Exception as exc:  # pragma: no cover - defensive wrapper
            raise RouteError(f"Path calculation failed: {exc}") from exc

        stations = [self.network.name_of(n) for n in numbers]
        segments = self._build_segments(stations, edges)
        transfers = self._build_transfers(stations, edges)

        lines: list[str] = []
        for edge in edges:
            if edge.line not in lines:
                lines.append(edge.line)

        distance = sum(edge.distance for edge in edges)
        try:
            fare = Sum_money(distance)
            estimated = calculate_estimated_time(distance, transfer_count)
        except (TypeError, ValueError) as exc:
            raise RouteError(f"Fare calculation failed: {exc}") from exc

        return RouteResult(
            start=start_std,
            end=end_std,
            config=config,
            stations=stations,
            segments=segments,
            transfers=transfers,
            lines=lines,
            distance_m=distance,
            fare=fare,
            transfer_count=transfer_count,
            estimated_time=estimated,
        )

    @staticmethod
    def _build_segments(stations: list[str], edges: list) -> list[Segment]:
        """Group consecutive edges belonging to the same line into segments."""
        segments: list[Segment] = []
        if not edges:
            return segments
        start_idx = 0
        for i in range(1, len(edges) + 1):
            if i == len(edges) or edges[i].line != edges[start_idx].line:
                run = edges[start_idx:i]
                segments.append(
                    Segment(
                        line=run[0].line,
                        from_station=stations[start_idx],
                        to_station=stations[i],
                        distance_m=sum(e.distance for e in run),
                        stops=len(run),
                    )
                )
                start_idx = i
        return segments

    @staticmethod
    def _build_transfers(stations: list[str], edges: list) -> list[TransferInfo]:
        """Identify the stations where the line changes."""
        transfers: list[TransferInfo] = []
        for i in range(1, len(edges)):
            if edges[i - 1].line != edges[i].line:
                transfers.append(
                    TransferInfo(
                        station=stations[i],
                        from_line=edges[i - 1].line,
                        to_line=edges[i].line,
                    )
                )
        return transfers
